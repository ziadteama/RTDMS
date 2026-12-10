"""Texting v3: is the driver texting on a phone? (docs/TEXTING.md)

Built from scratch after v2 was removed (decision D33: its upper-body action classifier, trained on
other datasets' cameras, said "texting" while the driver just sat). v3 splits the question into
three facts that can each be checked and tuned on their own:

1. **Hand in the texting zone.** Pose wrists (YOLO26n-pose, shared with the drinking check) give
   each hand. A hand counts when it is below the chin, in front of the body and away from the
   mouth (closer is drinking / eating; the ear is the call check's job).
2. **Phone in that hand.** A small binary classifier (phone / no_phone) looks at a square crop
   around the hand only. It is trained on hand crops from this camera (scripts/texting_*.py), so
   it never has to judge a whole scene.
3. **Eyes on the phone.** Head pitch or gaze down, relative to this driver's own baseline (median
   of the first seconds with a face). Holding a phone without looking at it is not texting.

TextingLogic turns those samples into a debounced on / off state over a short window. Everything
is in face-height units, so the camera distance does not matter. This module reports a score, a
quality and the debounced state; fusion owns the buzzer.

Train / run parity: the dataset builder calls `hand_crop` from here, so training crops and live
crops are cut, padded and contrast-stretched by the same code.
"""

from __future__ import annotations

import json
import time
from collections import deque
from collections.abc import Callable
from dataclasses import dataclass, field, fields
from pathlib import Path
from statistics import median
from typing import Any

import cv2
import numpy as np
import yaml

from .config import resolve_path
from .types import FaceObservation

L_ELBOW, R_ELBOW, L_WRIST, R_WRIST = 7, 8, 9, 10
ARMS = ((L_ELBOW, L_WRIST), (R_ELBOW, R_WRIST))
CHIN, FOREHEAD, LIP_T, LIP_B, R_EAR, L_EAR = 152, 10, 13, 14, 234, 454
PHONE_CLASS = "phone"

# Quality of one output.
OK = "ok"
NO_FACE = "no_face"          # no face this frame (and none within max_gap_s)
NO_HANDS = "no_hands"        # face seen, but pose found no wrist
WARMING_UP = "warming_up"    # head baseline not ready yet (look-down cannot be judged)
UNAVAILABLE = "unavailable"  # too few samples in the window to decide


@dataclass
class TextingConfig:
    model: str = "models/texting_v3"  # NCNN folder or .onnx (scripts/texting_train.py)
    # pose / hand check rate when this module needs its own pose (shared with --held otherwise)
    pose_dt: float = 0.15
    pose_threads: int = 1
    min_kpt_conf: float = 0.3
    hand_extend: float = 0.35  # hand = wrist + k * (wrist - elbow): the palm is past the wrist
    # hand crop: square of this many face heights around the hand, resized to the model input
    crop_side_fh: float = 1.4
    crop_px: int = 128
    # texting zone, in face heights from the chin / face centre
    zone_below_chin_fh: float = 0.25
    zone_max_below_fh: float = 5.0
    zone_half_width_fh: float = 2.5
    min_mouth_dist_fh: float = 1.0
    # per-sample: P(phone) at or above this = phone in hand
    p_phone: float = 0.6
    # temporal rule
    window_s: float = 1.5
    min_samples: int = 4
    on_frac: float = 0.6   # phone-in-hand fraction of pose samples in the window to switch on
    off_frac: float = 0.3  # ... and at or below this to switch off
    look_frac: float = 0.25  # fraction of face frames looking down (0 = do not require it)
    max_gap_s: float = 1.0   # no face / no pose for longer clears the history
    refractory_s: float = 3.0
    # look-down, relative to the driver's baseline
    pitch_down_deg: float = 12.0
    gaze_down_blendshape: float = 0.20
    gaze_down_iris: float = 0.10
    baseline_s: float = 10.0
    baseline_min: int = 30


def load_texting_config(path: str | Path | None = None) -> TextingConfig:
    """configs/texting.yaml (or `path`) over the defaults; unknown keys are an error."""
    p = resolve_path(path or "configs/texting.yaml")
    raw = yaml.safe_load(p.read_text(encoding="utf8")) if p.is_file() else None
    raw = raw or {}
    known = {f.name for f in fields(TextingConfig)}
    bad = set(raw) - known
    if bad:
        raise ValueError(f"{p}: unknown texting keys {sorted(bad)}")
    return TextingConfig(**raw)


# --------------------------------------------------------------------------- geometry


@dataclass
class FaceFrame:
    """What the hand geometry needs from the face mesh, in view pixels."""
    chin: np.ndarray
    mouth: np.ndarray
    center_x: float
    fh: float  # face height (forehead 10 .. chin 152)

    @classmethod
    def from_landmarks(cls, lm: np.ndarray) -> FaceFrame | None:
        lm = np.asarray(lm, dtype=np.float64)
        fh = float(np.linalg.norm(lm[FOREHEAD] - lm[CHIN]))
        if not np.isfinite(fh) or fh < 4:
            return None
        return cls(chin=lm[CHIN].copy(), mouth=(lm[LIP_T] + lm[LIP_B]) / 2,
                   center_x=float((lm[R_EAR, 0] + lm[L_EAR, 0]) / 2), fh=fh)


def hand_points(kpts: np.ndarray | None, cfg: TextingConfig) -> list[np.ndarray]:
    """Pose keypoints (17, 3) -> one point per visible hand (palm, a little past the wrist)."""
    if kpts is None:
        return []
    k = np.asarray(kpts, dtype=np.float64)
    out = []
    for elbow, wrist in ARMS:
        if k[wrist, 2] < cfg.min_kpt_conf:
            continue
        p = k[wrist, :2].copy()
        if k[elbow, 2] >= cfg.min_kpt_conf:
            p = p + cfg.hand_extend * (k[wrist, :2] - k[elbow, :2])
        out.append(p)
    return out


def in_texting_zone(hand: np.ndarray, face: FaceFrame, cfg: TextingConfig) -> bool:
    below = (hand[1] - face.chin[1]) / face.fh
    side = abs(hand[0] - face.center_x) / face.fh
    to_mouth = float(np.linalg.norm(hand - face.mouth)) / face.fh
    return (cfg.zone_below_chin_fh <= below <= cfg.zone_max_below_fh
            and side <= cfg.zone_half_width_fh
            and to_mouth >= cfg.min_mouth_dist_fh)


def stretch(img: np.ndarray) -> np.ndarray:
    """1st-99th percentile contrast stretch (IR frames are often flat)."""
    lo, hi = np.percentile(img, (1, 99))
    if hi - lo < 8:
        return img
    return np.clip((img.astype(np.float32) - lo) * (255.0 / (hi - lo)), 0, 255).astype(np.uint8)


def hand_crop(gray: np.ndarray, hand: np.ndarray, fh: float, cfg: TextingConfig) -> np.ndarray:
    """Square crop around the hand (edge-replicated past the image border), resized to
    crop_px x crop_px and contrast-stretched. The ONE crop function for training and runtime."""
    side = max(8, int(np.ceil(cfg.crop_side_fh * fh)))
    x = int(np.floor(hand[0] - side / 2))
    y = int(np.floor(hand[1] - side / 2))
    h, w = gray.shape[:2]
    pad = [max(0, -y), max(0, y + side - h), max(0, -x), max(0, x + side - w)]
    g = cv2.copyMakeBorder(gray, *pad, cv2.BORDER_REPLICATE) if any(pad) else gray
    patch = g[y + pad[0]:y + pad[0] + side, x + pad[2]:x + pad[2] + side]
    patch = cv2.resize(patch, (cfg.crop_px, cfg.crop_px), interpolation=cv2.INTER_AREA)
    return stretch(patch)


def zone_hands(kpts: np.ndarray | None, face: FaceFrame | None,
               cfg: TextingConfig) -> tuple[list[np.ndarray], int]:
    """(hands in the texting zone, number of hands seen)."""
    hands = hand_points(kpts, cfg)
    if face is None:
        return [], len(hands)
    return [h for h in hands if in_texting_zone(h, face, cfg)], len(hands)


# --------------------------------------------------------------------------- look-down


class HeadBaseline:
    """Median pitch / gaze-down over the first `baseline_s` seconds with a face."""

    def __init__(self, cfg: TextingConfig):
        self.cfg = cfg
        self._t0: float | None = None
        self._pitch: list[float] = []
        self._gaze: list[float] = []
        self.pitch: float | None = None
        self.gaze: float | None = None

    @property
    def ready(self) -> bool:
        return self.pitch is not None or self.gaze is not None

    def update(self, t: float, pitch: float | None, gaze: float | None) -> None:
        if self.ready:
            return
        if self._t0 is None:
            self._t0 = t
        if pitch is not None:
            self._pitch.append(pitch)
        if gaze is not None:
            self._gaze.append(gaze)
        n = max(len(self._pitch), len(self._gaze))
        if t - self._t0 >= self.cfg.baseline_s and n >= self.cfg.baseline_min:
            self.pitch = median(self._pitch) if self._pitch else None
            self.gaze = median(self._gaze) if self._gaze else None

    def looking_down(self, pitch: float | None, gaze: float | None,
                     gaze_source: str = "blendshape") -> bool | None:
        """None until the baseline is ready or when neither signal is available."""
        if not self.ready:
            return None
        votes = []
        if pitch is not None and self.pitch is not None:
            votes.append(pitch - self.pitch >= self.cfg.pitch_down_deg)
        if gaze is not None and self.gaze is not None:
            th = self.cfg.gaze_down_iris if gaze_source == "iris" else self.cfg.gaze_down_blendshape
            votes.append(gaze - self.gaze >= th)
        return any(votes) if votes else None


# --------------------------------------------------------------------------- temporal rule


@dataclass
class TextingLogic:
    """Window rule over pose samples (phone in hand?) and face frames (looking down?).

    update() takes one frame: `look` (True / False / None = cannot judge) and, on frames where pose
    ran, `phone_p` = the highest P(phone) over the hands in the zone (0.0 when no hand is in the
    zone; None when the hands could not be judged: no face or no wrist). Pure Python, so a cached
    run can be replayed with other thresholds (scripts/texting_eval.py --sweep).
    """
    cfg: TextingConfig
    samples: deque = field(default_factory=deque)  # (t, phone_p or None)
    looks: deque = field(default_factory=deque)    # (t, bool)
    on: bool = False
    off_t: float = -1e9
    last_seen: float | None = None

    def reset(self) -> None:
        self.samples.clear()
        self.looks.clear()
        self.on = False

    def update(self, t: float, look: bool | None, phone_p: float | None = None,
               pose_ran: bool = False) -> dict[str, Any]:
        c = self.cfg
        seen = look is not None or (pose_ran and phone_p is not None)
        if seen:
            if self.last_seen is not None and t - self.last_seen > c.max_gap_s:
                self.samples.clear()
                self.looks.clear()
            self.last_seen = t
        if look is not None:
            self.looks.append((t, look))
        if pose_ran:
            self.samples.append((t, phone_p))
        lo = t - c.window_s
        while self.samples and self.samples[0][0] < lo:
            self.samples.popleft()
        while self.looks and self.looks[0][0] < lo:
            self.looks.popleft()

        judged = [p for _, p in self.samples if p is not None]
        stale = self.last_seen is None or t - self.last_seen > c.max_gap_s
        if stale or len(judged) < c.min_samples:
            if self.on:
                self.on, self.off_t = False, t
            return {"texting": None, "score": None, "phone_frac": None, "look_frac": None,
                    "onset": False}
        phone_frac = sum(p >= c.p_phone for p in judged) / len(judged)
        look_frac = (sum(v for _, v in self.looks) / len(self.looks)) if self.looks else 0.0
        look_ok = c.look_frac <= 0 or look_frac >= c.look_frac
        onset = False
        if not self.on and phone_frac >= c.on_frac and look_ok and t - self.off_t >= c.refractory_s:
            self.on, onset = True, True
        elif self.on and phone_frac <= c.off_frac:
            self.on, self.off_t = False, t
        # score: how much of the window looks like texting (0..1), for fusion / logs
        score = phone_frac * (min(1.0, look_frac / c.look_frac) if c.look_frac > 0 else 1.0)
        return {"texting": self.on, "score": round(score, 3), "phone_frac": round(phone_frac, 3),
                "look_frac": round(look_frac, 3), "onset": onset}


# --------------------------------------------------------------------------- classifier


class PhoneInHand:
    """Binary hand-crop classifier: crop (crop_px, crop_px) uint8 gray -> P(phone).

    Loads an Ultralytics classify export: an NCNN folder (model.ncnn.param / .bin /
    metadata.yaml, the Pi runtime) or an .onnx file run by OpenCV DNN (no onnxruntime on the Pi;
    class names from metadata.yaml or classes.json next to it).
    """

    def __init__(self, path: str | Path, threads: int = 1):
        p = resolve_path(path)
        self.kind = "ncnn" if (p / "model.ncnn.param").is_file() else "onnx"
        if self.kind == "ncnn":
            import ncnn

            self._ncnn = ncnn
            self.net = ncnn.Net()
            self.net.opt.num_threads = threads
            self.net.opt.use_vulkan_compute = False
            self.net.load_param(str(p / "model.ncnn.param"))
            self.net.load_model(str(p / "model.ncnn.bin"))
            names = _names(p / "metadata.yaml")
            self.inp, self.out = self.net.input_names()[0], self.net.output_names()[0]
        else:
            onnx = p if p.suffix == ".onnx" else p / "model.onnx"
            if not onnx.is_file():
                raise FileNotFoundError(
                    f"no texting model at {p}: train one with scripts/texting_train.py "
                    "(docs/TEXTING.md)")
            self.net = cv2.dnn.readNetFromONNX(str(onnx))
            meta = onnx.with_name("metadata.yaml")
            names = _names(meta) if meta.is_file() else json.loads(
                onnx.with_name("classes.json").read_text(encoding="utf8"))
        if PHONE_CLASS not in names:
            raise ValueError(f"{p}: classes {names} have no '{PHONE_CLASS}'")
        self.idx = names.index(PHONE_CLASS)

    def __call__(self, crop: np.ndarray) -> float:
        x = np.repeat((crop.astype(np.float32) / 255.0)[None], 3, 0)  # (3, H, W)
        if self.kind == "ncnn":
            ex = self.net.create_extractor()
            ex.input(self.inp, self._ncnn.Mat(np.ascontiguousarray(x)))
            p = np.array(ex.extract(self.out)[1]).reshape(-1)
        else:
            self.net.setInput(x[None])
            p = self.net.forward().reshape(-1)
        return float(p[self.idx])


def _names(meta: Path) -> list[str]:
    m = yaml.safe_load(meta.read_text(encoding="utf8"))
    n = m["names"]
    return [n[i] for i in range(len(n))] if isinstance(n, dict) else list(n)


# --------------------------------------------------------------------------- live detector


class TextingDetector:
    """Per frame: feed(t, gray view, face, kpts). `kpts` is the driver's pose (17, 3) on frames
    where pose ran (None otherwise); pose itself is shared, see PoseSampler."""

    def __init__(self, cfg: TextingConfig, classifier: Callable[[np.ndarray], float]):
        self.cfg = cfg
        self.classify = classifier
        self.baseline = HeadBaseline(cfg)
        self.logic = TextingLogic(cfg)
        self.hands: list[tuple[np.ndarray, float]] = []  # last zone hands + P(phone), drawing
        self.fh: float | None = None
        self.state: dict[str, Any] = {}
        self.last_obs: tuple[bool | None, float | None, bool] = (None, None, False)

    def feed(self, t: float, gray: np.ndarray, face: FaceObservation | None,
             kpts: np.ndarray | None, pose_ran: bool) -> dict[str, Any]:
        t0 = time.perf_counter()
        ff = FaceFrame.from_landmarks(face.landmarks) if face is not None else None
        look = None
        if face is not None:
            self.baseline.update(t, face.pitch_deg, face.gaze_down)
            look = self.baseline.looking_down(face.pitch_deg, face.gaze_down, face.gaze_source)
        phone_p = None
        n_hands = 0
        if pose_ran:
            hands, n_hands = zone_hands(kpts, ff, self.cfg)
            self.hands = []
            if ff is not None and n_hands:
                self.fh = ff.fh
                ps = [self.classify(hand_crop(gray, h, ff.fh, self.cfg)) for h in hands]
                self.hands = list(zip(hands, ps, strict=True))
                phone_p = max(ps) if ps else 0.0
        self.last_obs = (look, phone_p, pose_ran)  # logic inputs, cached by texting_eval.py
        out = self.logic.update(t, look, phone_p, pose_ran)
        if out["texting"] is not None:
            quality = OK
        elif face is None:
            quality = NO_FACE
        elif not self.baseline.ready and self.cfg.look_frac > 0:
            quality = WARMING_UP
        elif pose_ran and n_hands == 0:
            quality = NO_HANDS
        else:
            quality = UNAVAILABLE
        self.state = {
            "texting": out["texting"], "score": out["score"], "quality": quality,
            "phone_frac": out["phone_frac"], "look_frac": out["look_frac"],
            "look_down": look, "phone_p": None if phone_p is None else round(phone_p, 3),
            "hands_in_zone": len(self.hands) if pose_ran else None,
            "onsets": ["texting"] if out["onset"] else [],
            "ms": round((time.perf_counter() - t0) * 1000, 1),
        }
        return self.state

    def draw(self, frame: np.ndarray) -> None:
        """Hand crops: red = phone (P >= p_phone), white = empty hand; thick when texting is on."""
        if self.fh is None:
            return
        side = self.cfg.crop_side_fh * self.fh
        for h, p in self.hands:
            colour = (0, 0, 255) if p >= self.cfg.p_phone else (255, 255, 255)
            x1, y1 = int(h[0] - side / 2), int(h[1] - side / 2)
            cv2.rectangle(frame, (x1, y1), (int(x1 + side), int(y1 + side)), colour,
                          3 if self.state.get("texting") else 1)
            cv2.putText(frame, f"phone {p:.2f}", (x1, y1 - 6), 0, 0.5, colour, 1, cv2.LINE_AA)


class PoseSampler:
    """Runs a pose estimator at most every `dt` seconds and returns the driver's keypoints.

    `estimate(gray, face_center) -> kpts (17, 3) | None`. Returns (kpts, ran)."""

    def __init__(self, estimate: Callable[[np.ndarray, np.ndarray | None], np.ndarray | None],
                 dt: float):
        self.estimate, self.dt = estimate, dt
        self.last = -1e9
        self.kpts: np.ndarray | None = None

    def sample(self, t: float, gray: np.ndarray,
               face_center: np.ndarray | None) -> tuple[np.ndarray | None, bool]:
        if t - self.last < self.dt:
            return self.kpts, False
        self.last = t
        self.kpts = self.estimate(gray, face_center)
        return self.kpts, True


def ncnn_pose_estimator(weights: str, imgsz: int, threads: int):
    """PoseSampler callable backed by the shipped YOLO26n-pose NCNN model."""
    from .config import PoseConfig
    from .pose import PoseEstimator, driver_person

    est = PoseEstimator(PoseConfig(weights=weights, imgsz=imgsz, num_threads=threads))

    def estimate(gray: np.ndarray, face_center: np.ndarray | None) -> np.ndarray | None:
        person = driver_person(est.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)), face_center)
        return None if person is None else person.kpts

    return estimate
