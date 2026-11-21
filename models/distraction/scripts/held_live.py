"""Eating / drinking (held object) for the live stream: stream.py --held. ONE alert, one model.

Hand at the mouth + an object in the hand -> EATING/DRINKING:

- pose (YOLO26n-pose 320, NCNN) about every 0.1 s gives the wrists / elbows;
- hand point within K = 1.25 face heights of the mouth -> a square crop over mouth + hand;
- the held-object model (held_cup.onnx: object in hand vs empty hand) on that crop + the sip rule
  (held_alerts.DrinkingRule, held_params.json: p 0.5, window 0.3 s); no check while the v2 phone
  alert is on (phone veto).

What it catches (SynDD test drivers, hand-at-mouth samples): drinking 13/18 events, 0 false alarms
(yawns / hand on face / phone have no object, so they do not fire). Eating is only caught when the
food is visible: the model was trained on cups / bottles, and a ready-made COCO detector found
food in 1/38 eating events of these videos, so a separate eating model is not used.

The ONNX model runs with OpenCV's DNN module (the Pi has no onnxruntime; outputs match
onnxruntime to ~1e-6). Geometry and the rule are action_v1/src/held_runtime.py and
held_alerts.py, the same code the offline evaluation used.
"""

from __future__ import annotations

import json
import sys
import time
from pathlib import Path

import cv2
import numpy as np

DIST = Path(__file__).resolve().parents[1]
sys.path.append(str(DIST / "action_v1" / "src"))  # after scripts/: action_v1/src has its own hybrid.py etc.

from held_alerts import DrinkingRule  # noqa: E402
from held_runtime import K, hand_geometry, pose_mouth, square_cover  # noqa: E402

from rtdms_distraction.config import PoseConfig  # noqa: E402
from rtdms_distraction.pose import PoseEstimator, driver_person  # noqa: E402

POSE_DT = 0.095  # pose + object check ~10 per second (the evaluation caches were 10 fps)


def crop_input(gray128: np.ndarray) -> np.ndarray:
    return np.repeat((gray128.astype(np.float32) / 255.0)[None, None], 3, 1)


class HeldLive:
    def __init__(self, folder: Path, pose_weights: str = "models/yolo26n_pose_320_ncnn_model"):
        folder = Path(folder)
        sel = json.loads((folder / "held_params.json").read_text())
        self.fit = json.loads((folder / "mouth_fit.json").read_text())
        self.net = cv2.dnn.readNetFromONNX(str(folder / "held_cup.onnx"))
        self.rule = DrinkingRule(**sel["params"])
        self.phone_veto = bool(sel.get("phone_veto", True))
        self.pose = PoseEstimator(PoseConfig(weights=pose_weights, num_threads=2))
        self.kp = None
        self.last_pose = -1e9
        self.last_mesh = None
        self.hand = None  # (center, side) of the mouth-hand square, for drawing
        self.near = False
        self.state = dict(eating_drinking=False, near=False, object=None, ms=0.0)

    def _object(self, img: np.ndarray) -> float:
        """P(object in hand); class 0 = cup_bottle, 1 = empty_hand."""
        self.net.setInput(crop_input(img))
        return float(self.net.forward().reshape(-1)[0])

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
        if t - self.last_pose < POSE_DT:
            return dict(self.state, onsets=[])
        t0 = time.perf_counter()
        self.last_pose = t
        face_c = None if lm is None else (lm[10] + lm[152]) / 2
        person = driver_person(self.pose.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)), face_c)
        self.kp = person.kpts if person is not None else None
        mouth, fh = self._mouth(t, lm, self.kp)
        near, p_obj, self.hand = False, None, None
        if mouth is not None and self.kp is not None and fh and fh > 1:
            d, crop = hand_geometry(self.kp, np.asarray(mouth), fh)
            near = d is not None and d <= K
            self.hand = crop
        near = near and not (self.phone_veto and phone_on)
        if near:
            p_obj = self._object(square_cover(gray, *self.hand))
        on, onset = self.rule.update(t, near, p_obj, pitch)
        self.near = near
        self.state = dict(eating_drinking=bool(on), near=bool(near),
                          object=None if p_obj is None else round(p_obj, 2),
                          ms=round((time.perf_counter() - t0) * 1000, 1))
        return dict(self.state, onsets=["eating/drinking"] if onset else [])

    def draw(self, frame: np.ndarray) -> None:
        """Wrists, the mouth-hand square (white when the hand is at the mouth) on the view."""
        if self.kp is not None:
            for w in (9, 10):
                if self.kp[w, 2] >= 0.3:
                    cv2.circle(frame, (int(self.kp[w, 0]), int(self.kp[w, 1])), 7, (0, 200, 255), -1)
        if self.hand is not None:
            c, s = self.hand
            colour = (255, 255, 255) if self.near else (90, 90, 90)
            cv2.rectangle(frame, (int(c[0] - s / 2), int(c[1] - s / 2)),
                          (int(c[0] + s / 2), int(c[1] + s / 2)), colour, 2)
