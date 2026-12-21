"""Eating for the live stream: stream.py --eating (models/eating_v1).

Separate from drinking (held_live.py, unchanged). Per pose sample:
- hand at the mouth: the SAME geometry and 128 px crop as the drinking check (held_live.grip_crop
  + held_runtime.square_cover). With --held running, its wrists and crop are reused (no second
  pose model); without it, this module runs its own pose at the same rate;
- eat_mouth.onnx on that crop: food / cup / empty;
- chewing from the face mesh every frame (rules.ChewingDetector);
- rtdms_distraction.eating.EatingRule turns bites + chewing into an episode, and
  eating.resolve keeps it from being reported together with drinking.

OpenCV DNN for the ONNX model (the Pi has no onnxruntime).
"""

from __future__ import annotations

import json
import time
from pathlib import Path

import cv2
import numpy as np
from held_live import POSE_DT, crop_input, grip_crop
from held_runtime import K, pose_mouth, square_cover

from rtdms_distraction.config import ChewingConfig, PoseConfig
from rtdms_distraction.eating import EatingParams, EatingRule
from rtdms_distraction.rules import ChewingDetector

CLASSES = ("food", "cup", "empty")


class EatMouthModel:
    def __init__(self, folder: Path):
        folder = Path(folder)
        self.net = cv2.dnn.readNetFromONNX(str(folder / "eat_mouth.onnx"))
        names = json.loads((folder / "classes.json").read_text())["names"]
        self.index = {n: names.index(n) for n in CLASSES}

    def __call__(self, crop128: np.ndarray) -> dict[str, float]:
        self.net.setInput(crop_input(crop128))
        p = self.net.forward().reshape(-1)
        return {n: float(p[i]) for n, i in self.index.items()}


class EatingLive:
    def __init__(self, folder: Path, held=None,
                 pose_weights: str = "models/yolo26n_pose_320_ncnn_model"):
        folder = Path(folder)
        self.model = EatMouthModel(folder)
        pf = folder / "eating_params.json"
        params = json.loads(pf.read_text()).get("params") if pf.is_file() else None
        self.rule = EatingRule(EatingParams.from_dict(params))
        self.chew = ChewingDetector(ChewingConfig())
        self.held = held
        self.pose = None
        self.fit = None
        if held is None:
            from rtdms_distraction.pose import PoseEstimator

            self.pose = PoseEstimator(PoseConfig(weights=pose_weights, num_threads=1))
            self.fit = json.loads((folder / "mouth_fit.json").read_text())
        self.last_sample = -1e9
        self.last_mesh = None
        self.kp = None
        self.hand = None
        self.near = False
        self.probs: dict[str, float] | None = None
        self.state = dict(eating=False, onset=False, bites=0, chewing=False, last_bite=None,
                          last_sip=None, visit=None, near=False, probs=None, ms=0.0)

    def _own_geometry(self, t, gray, lm):
        from rtdms_distraction.pose import driver_person

        face_c = None if lm is None else (lm[10] + lm[152]) / 2
        person = driver_person(self.pose.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)), face_c)
        self.kp = person.kpts if person is not None else None
        mouth = fh = None
        if lm is not None:
            mouth, fh = (lm[13] + lm[14]) / 2, float(np.linalg.norm(lm[10] - lm[152]))
            self.last_mesh = (t, mouth, fh)
        elif self.last_mesh is not None and t - self.last_mesh[0] <= 1:
            _, mouth, fh = self.last_mesh
        elif self.kp is not None:
            got = pose_mouth(self.kp, self.fit)
            if got is not None:
                mouth, fh = got
        if mouth is None or self.kp is None or not fh or fh <= 1:
            return False, None
        d, crop = grip_crop(self.kp, mouth, fh)
        return d is not None and d <= K, crop

    def feed(self, t: float, gray: np.ndarray, face, phone_on: bool) -> dict:
        """gray: driver view; face: FaceObservation or None; phone_on: call / texting / phone
        at the ear (same veto as drinking). Call after held.feed() on the same frame."""
        if face is not None:
            self.chew.update(t, face.jaw_open, face.jaw_source, face.lip_ratio)
        if self.held is not None:
            if self.held.last_pose != t:  # drinking skipped this frame: so do we
                return dict(self.state, onset=False)
            self.kp, self.hand = self.held.kp, self.held.hand
            near = bool(self.held.near)  # already phone-vetoed
        else:
            if t - self.last_sample < POSE_DT:
                return dict(self.state, onset=False)
            near, self.hand = self._own_geometry(t, gray,
                                                 face.landmarks if face is not None else None)
        t0 = time.perf_counter()
        self.last_sample = t
        self.probs = self.model(square_cover(gray, *self.hand)) if near and self.hand else None
        p = self.probs or {}
        chewing = self.chew.analyze().chewing
        out = self.rule.update(t, near, p.get("food"), p.get("cup"), chewing, phone_on)
        self.near = near
        self.state = dict(out, near=near,
                          probs=None if p == {} else {k: round(v, 2) for k, v in p.items()},
                          ms=round((time.perf_counter() - t0) * 1000, 1))
        return self.state

    def draw(self, frame: np.ndarray) -> None:
        """'food' / 'cup' over the mouth-hand square when the model sees it."""
        if self.hand is None or not self.probs:
            return
        c, s = self.hand
        top = max(self.probs, key=self.probs.get)
        if top == "empty":
            return
        colour = (0, 0, 255) if self.state["eating"] else (255, 200, 0)
        cv2.putText(frame, f"{top} {self.probs[top]:.2f}",
                    (int(c[0] - s / 2), int(c[1] + s / 2) + 18), 0, 0.6, colour, 2, cv2.LINE_AA)
