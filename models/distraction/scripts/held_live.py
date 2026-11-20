"""Drinking + eating (held object) for the live stream: stream.py --held.

The held-object work in action_v1/ (HELD_OBJECT.md, ir_report.md), wired into the live loop:

- pose (YOLO26n-pose 320, NCNN) about every 0.1 s gives the wrists / elbows;
- hand point within K = 1.25 face heights of the mouth -> a square crop over mouth + hand;
- DRINKING: the IR-4 cup model (held_cup.onnx) on that crop + DrinkingRule (held_params.json:
  p 0.5, x 10, window 0.3), no cup check while the v2 phone alert is on (phone veto);
- EATING (experimental, 13/19 on the IR test at ~10 false alerts/h): every ~0.3 s the IR-3
  backbone (eat_backbone.onnx) gives 1280 features + cup probability for the crop (zeros when the
  hand is not at the mouth); the GRU head (eat_head.onnx) reads the last 7 samples (~2.1 s) when
  >= 2 had the hand at the mouth; alert when the mean P(eating) of the last 5 samples > 0.98,
  30 s refractory; no eating while the phone alert is on or was in the last 2 s, nor within 1 s
  of the drinking alert.

The ONNX models run with OpenCV's DNN module (the Pi has no onnxruntime; outputs match
onnxruntime to ~1e-6). Geometry and the drinking rule are action_v1/src/held_runtime.py and
held_alerts.py, the same code the offline evaluation used.
"""

from __future__ import annotations

import json
import sys
import time
from collections import deque
from pathlib import Path

import cv2
import numpy as np

DIST = Path(__file__).resolve().parents[1]
sys.path.append(str(DIST / "action_v1" / "src"))  # after scripts/: action_v1/src has its own hybrid.py etc.

from held_alerts import DrinkingRule  # noqa: E402
from held_runtime import K, hand_geometry, pose_mouth, square_cover  # noqa: E402

from rtdms_distraction.config import PoseConfig  # noqa: E402
from rtdms_distraction.pose import PoseEstimator, driver_person  # noqa: E402

POSE_DT = 0.095  # pose + drinking check ~10 per second (the evaluation caches were 10 fps)
EAT_DT = 0.29  # eating samples ~3.3 per second (every 3rd 10 fps sample in training)
EAT_T, EAT_MIN_NEAR = 7, 2
EAT_SHOW_S = 5.0  # an eating onset is shown as an alert for this long


class OnnxNet:
    def __init__(self, path: Path, threads: int = 2):
        cv2.setNumThreads(max(cv2.getNumThreads(), threads))
        self.net = cv2.dnn.readNetFromONNX(str(path))
        self.names = self.net.getUnconnectedOutLayersNames()

    def __call__(self, x: np.ndarray, outputs: list[str] | None = None):
        self.net.setInput(np.ascontiguousarray(x, np.float32))
        return self.net.forward(outputs or list(self.names))


def crop_input(gray128: np.ndarray) -> np.ndarray:
    return np.repeat((gray128.astype(np.float32) / 255.0)[None, None], 3, 1)


class HeldLive:
    def __init__(self, folder: Path, pose_weights: str = "models/yolo26n_pose_320_ncnn_model"):
        folder = Path(folder)
        sel = json.loads((folder / "held_params.json").read_text())
        self.fit = json.loads((folder / "mouth_fit.json").read_text())
        self.cup = OnnxNet(folder / "held_cup.onnx")
        self.cup_index = 0  # names: 0 cup_bottle, 1 empty_hand
        self.rule = DrinkingRule(**sel["params"])
        self.phone_veto = bool(sel.get("phone_veto", True))
        e = sel["eating"]
        self.eat_thr, self.eat_m, self.eat_refr = float(e["thr"]), int(e["m"]), float(e["refractory_s"])
        self.backbone = OnnxNet(folder / "eat_backbone.onnx")
        self.head = OnnxNet(folder / "eat_head.onnx")
        self.pose = PoseEstimator(PoseConfig(weights=pose_weights, num_threads=2))
        self.kp = None
        self.last_pose = -1e9
        self.last_mesh = None
        self.crop = None  # (center, side) of the last near crop, for drawing
        self.hand = None
        self.steps: deque = deque(maxlen=EAT_T)
        self.eat_p: deque = deque(maxlen=self.eat_m)
        self.last_eat_sample = -1e9
        self.last_eat_onset = -1e9
        self.last_phone = -1e9
        self.last_drink = -1e9
        self.state = dict(drinking=False, eating=False, near=False, cup=None, eat_p=None, ms=0.0)

    def _mouth(self, t, lm, kp):
        if lm is not None:
            mouth, fh = (lm[13] + lm[14]) / 2, float(np.linalg.norm(lm[10] - lm[152]))
            self.last_mesh = (t, mouth, fh)
            return mouth, fh
        if self.last_mesh is not None and t - self.last_mesh[0] <= 1:
            return self.last_mesh[1], self.last_mesh[2]
        if kp is not None:
            got = pose_mouth(kp, self.fit)
            if got is not None:
                return got
        return None, None

    def feed(self, t: float, gray: np.ndarray, lm, pitch, phone_on: bool) -> dict:
        """gray: driver view; lm: face mesh (N, 2) in view pixels or None; pitch: head pitch
        (positive = down) or None; phone_on: the v2 call / texting alert is on."""
        if phone_on:
            self.last_phone = t
        onsets = []
        if t - self.last_pose < POSE_DT:
            if self.state["eating"] and t - self.last_eat_onset > EAT_SHOW_S:
                self.state["eating"] = False
            return dict(self.state, onsets=onsets)
        t0 = time.perf_counter()
        self.last_pose = t
        bgr = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
        face_c = None if lm is None else (lm[10] + lm[152]) / 2
        person = driver_person(self.pose.detect(bgr), face_c)
        self.kp = person.kpts if person is not None else None
        mouth, fh = self._mouth(t, lm, self.kp)
        near, crop, p_cup, img = False, None, None, None
        self.hand = None
        if mouth is not None and self.kp is not None and fh and fh > 1:
            d, crop = hand_geometry(self.kp, np.asarray(mouth), fh)
            near = d is not None and d <= K
            if crop is not None:
                self.hand = crop
        veto = self.phone_veto and phone_on
        if near and not veto:
            img = square_cover(gray, *crop)
            p_cup = float(np.asarray(self.cup(crop_input(img))[0]).reshape(-1)[self.cup_index])
        on, onset = self.rule.update(t, near and not veto, p_cup, pitch)
        if on:
            self.last_drink = t
        if onset:
            onsets.append("drinking")
        # eating: one sample every ~0.3 s
        p_eat = self.state["eat_p"]
        if t - self.last_eat_sample >= EAT_DT:
            self.last_eat_sample = t
            step = np.zeros(1282, np.float32)
            if near:
                img = img if img is not None else square_cover(gray, *crop)
                feats, cup = self.backbone(crop_input(img), ["features", "cup"])
                step[:1280] = np.asarray(feats).reshape(-1)
                step[1280] = float(np.asarray(cup).reshape(-1)[0])
                step[1281] = 1.0
            self.steps.append(step)
            p_eat = 0.0
            if len(self.steps) == EAT_T and sum(s[1281] for s in self.steps) >= EAT_MIN_NEAR:
                logits = np.asarray(self.head(np.stack(self.steps)[None])[0]).reshape(-1)
                e = np.exp(logits - logits.max())
                p_eat = float(e[0] / e.sum())
            if t - self.last_phone <= 2.0 or t - self.last_drink <= 1.0:
                p_eat = 0.0
            self.eat_p.append(p_eat)
            if (len(self.eat_p) == self.eat_m and float(np.mean(self.eat_p)) > self.eat_thr
                    and t - self.last_eat_onset >= self.eat_refr):
                self.last_eat_onset = t
                onsets.append("eating")
        self.crop = crop if near else None
        self.state = dict(drinking=bool(on), eating=t - self.last_eat_onset <= EAT_SHOW_S,
                          near=bool(near), cup=None if p_cup is None else round(p_cup, 2),
                          eat_p=None if p_eat is None else round(float(p_eat), 2),
                          ms=round((time.perf_counter() - t0) * 1000, 1))
        return dict(self.state, onsets=onsets)

    def draw(self, frame: np.ndarray) -> None:
        """Wrists, the mouth-hand crop (white when near) on the view (top-left of the frame)."""
        if self.kp is not None:
            for w in (9, 10):
                if self.kp[w, 2] >= 0.3:
                    cv2.circle(frame, (int(self.kp[w, 0]), int(self.kp[w, 1])), 7, (0, 200, 255), -1)
        if self.hand is not None:
            c, s = self.hand
            colour = (255, 255, 255) if self.crop is not None else (90, 90, 90)
            cv2.rectangle(frame, (int(c[0] - s / 2), int(c[1] - s / 2)),
                          (int(c[0] + s / 2), int(c[1] + s / 2)), colour, 2)
