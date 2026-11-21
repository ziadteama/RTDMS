"""Eating / drinking for the live stream: stream.py --held. ONE alert, says which.

Hand at the mouth + an object in the hand -> EATING or DRINKING:

- pose (YOLO26n-pose 320, NCNN) about every 0.1 s gives the wrists / elbows;
- hand point within K = 1.25 face heights of the mouth -> a square crop over mouth + hand;
- held_food3.onnx on that crop (128 px grey): cup_bottle / empty_hand / food. The IR cup model
  fine-tuned with real food at the mouth (EBDD drivers' snacks, COCO photos), see the model card;
- the ready-made COCO detector (yolo26n_coco_320.onnx) adds named drinks / foods, at most every
  0.2 s and only while the hand is at the mouth;
- fast rule: ON when >= 3 of the last 5 samples (~0.5 s) have the hand at the mouth with an
  object (P(cup) + P(food) >= 0.95, or COCO drink / food >= 0.5); OFF when <= 1 of 5. EATING if
  food was seen in the window (P(food) >= 0.5 and > P(cup), or COCO food), else DRINKING. No
  check while the v2 phone alert is on (phone veto).

The 0.95 object threshold was picked on SynDD validation (held_food3 card in models/README.md).
The ONNX models run with OpenCV's DNN module (the Pi has no onnxruntime).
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

from held_runtime import K, hand_geometry, pose_mouth, square_cover  # noqa: E402

from rtdms_distraction.config import PoseConfig  # noqa: E402
from rtdms_distraction.pose import PoseEstimator, driver_person  # noqa: E402

POSE_DT = 0.095  # pose + object check ~10 per second
COCO_DT = 0.19  # COCO detector at most ~5 per second (only while the hand is at the mouth)
COCO_SIZE = 320
DRINKS = {39: "bottle", 40: "wine glass", 41: "cup"}
FOOD = {46: "banana", 47: "apple", 48: "sandwich", 49: "orange", 50: "broccoli", 51: "carrot",
        52: "hot dog", 53: "pizza", 54: "donut", 55: "cake"}
P_OBJECT, P_FOOD, P_COCO = 0.95, 0.5, 0.5
WIN, ON_N, OFF_N = 5, 3, 1


def crop_input(gray128: np.ndarray) -> np.ndarray:
    return np.repeat((gray128.astype(np.float32) / 255.0)[None, None], 3, 1)


def square(gray: np.ndarray, center, side: float, size: int) -> np.ndarray:
    """Square crop (edge-replicated outside the image) resized to size x size, no stretch."""
    side = max(2, int(np.ceil(side)))
    x, y = int(np.floor(center[0] - side / 2)), int(np.floor(center[1] - side / 2))
    hh, ww = gray.shape
    pad = [max(0, -y), max(0, y + side - hh), max(0, -x), max(0, x + side - ww)]
    g = cv2.copyMakeBorder(gray, *pad, cv2.BORDER_REPLICATE)
    patch = g[y + pad[0]:y + pad[0] + side, x + pad[2]:x + pad[2] + side]
    return cv2.resize(patch, (size, size), interpolation=cv2.INTER_AREA)


class HeldLive:
    def __init__(self, folder: Path, pose_weights: str = "models/yolo26n_pose_320_ncnn_model"):
        folder = Path(folder)
        sel = json.loads((folder / "held_params.json").read_text())
        self.fit = json.loads((folder / "mouth_fit.json").read_text())
        self.model = cv2.dnn.readNetFromONNX(str(folder / "held_food3.onnx"))
        self.coco = cv2.dnn.readNetFromONNX(str(folder / "yolo26n_coco_320.onnx"))
        self.phone_veto = bool(sel.get("phone_veto", True))
        self.pose = PoseEstimator(PoseConfig(weights=pose_weights, num_threads=2))
        self.kp = None
        self.last_pose = self.last_coco = -1e9
        self.coco_out = (0.0, 0.0, None)  # (drink conf, food conf, name)
        self.last_mesh = None
        self.hand = None  # (center, side) of the mouth-hand square, for drawing
        self.near = False
        self.window: deque = deque(maxlen=WIN)  # (has_object, is_food) per sample
        self.on = False
        self.kind = None
        self.state = dict(eating_drinking=False, kind=None, near=False, object=None, seen=None,
                          ms=0.0)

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

    def _classify(self, gray) -> tuple[float, float]:
        """(P(cup / bottle), P(food)) for the mouth-hand crop; classes cup_bottle, empty_hand, food."""
        self.model.setInput(crop_input(square_cover(gray, *self.hand)))
        p = self.model.forward().reshape(-1)
        return float(p[0]), float(p[2])

    def _coco(self, gray) -> tuple[float, float, str | None]:
        img = square(gray, *self.hand, COCO_SIZE)
        x = np.repeat((img.astype(np.float32) / 255.0)[None, None], 3, 1)
        self.coco.setInput(x)
        scores = self.coco.forward().reshape(84, -1)[4:]  # (80 classes, anchors), already sigmoid
        best = scores.max(1)
        d = max(DRINKS, key=lambda c: best[c])
        f = max(FOOD, key=lambda c: best[c])
        name = FOOD[f] if best[f] >= P_COCO else (DRINKS[d] if best[d] >= P_COCO else None)
        return float(best[d]), float(best[f]), name

    def feed(self, t: float, gray: np.ndarray, lm, pitch, phone_on: bool) -> dict:
        """gray: driver view; lm: face mesh (N, 2) in view pixels or None; pitch: unused;
        phone_on: the v2 call / texting alert is on."""
        if t - self.last_pose < POSE_DT:
            return dict(self.state, onsets=[])
        t0 = time.perf_counter()
        self.last_pose = t
        face_c = None if lm is None else (lm[10] + lm[152]) / 2
        person = driver_person(self.pose.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)), face_c)
        self.kp = person.kpts if person is not None else None
        mouth, fh = self._mouth(t, lm, self.kp)
        near, self.hand = False, None
        if mouth is not None and self.kp is not None and fh and fh > 1:
            d, crop = hand_geometry(self.kp, np.asarray(mouth), fh)
            near = d is not None and d <= K
            self.hand = crop
        near = near and not (self.phone_veto and phone_on)
        obj, has, food, seen = None, False, False, None
        if near:
            p_cup, p_food = self._classify(gray)
            if t - self.last_coco >= COCO_DT:
                self.last_coco = t
                self.coco_out = self._coco(gray)
            c_drink, c_food, seen = self.coco_out
            model_obj = p_cup + p_food >= P_OBJECT
            food = (model_obj and p_food >= P_FOOD and p_food > p_cup) or c_food >= P_COCO
            has = model_obj or food or c_drink >= P_COCO
            obj = round(p_cup + p_food, 2)
            if seen is None and model_obj:
                seen = "food" if p_food > p_cup else "drink"
        else:
            self.last_coco = -1e9
            self.coco_out = (0.0, 0.0, None)
        self.window.append((has, food))
        hits = sum(h for h, _ in self.window)
        onsets = []
        if not self.on and hits >= ON_N:
            self.on = True
            self.kind = "eating" if any(f for _, f in self.window) else "drinking"
            onsets.append(self.kind)
        elif self.on:
            if self.kind != "eating" and any(f for _, f in self.window):
                self.kind = "eating"
                onsets.append(self.kind)
            if hits <= OFF_N:
                self.on, self.kind = False, None
        self.near = near
        self.state = dict(eating_drinking=self.on, kind=self.kind, near=bool(near), object=obj,
                          seen=seen if near else None,
                          ms=round((time.perf_counter() - t0) * 1000, 1))
        return dict(self.state, onsets=onsets)

    def draw(self, frame: np.ndarray) -> None:
        """Wrists, the mouth-hand square (red on alert, white when the hand is at the mouth)."""
        if self.kp is not None:
            for w in (9, 10):
                if self.kp[w, 2] >= 0.3:
                    cv2.circle(frame, (int(self.kp[w, 0]), int(self.kp[w, 1])), 7, (0, 200, 255), -1)
        if self.hand is not None:
            c, s = self.hand
            colour = (0, 0, 255) if self.on else ((255, 255, 255) if self.near else (90, 90, 90))
            cv2.rectangle(frame, (int(c[0] - s / 2), int(c[1] - s / 2)),
                          (int(c[0] + s / 2), int(c[1] + s / 2)), colour, 2)
            if self.state.get("seen"):
                cv2.putText(frame, self.state["seen"], (int(c[0] - s / 2), int(c[1] - s / 2) - 6),
                            0, 0.6, colour, 2, cv2.LINE_AA)
