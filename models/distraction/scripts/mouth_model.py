"""The shared mouth model (models/eating_v1/eat_mouth.onnx): 128 px gray crop of the hand at the
mouth -> P(food), P(cup), P(empty). One inference per hand-at-mouth sample serves both drinking
(P(cup), held_live.py with shared=...) and eating (eating_live.py).

OpenCV DNN for the ONNX model (the Pi has no onnxruntime)."""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

CLASSES = ("food", "cup", "empty")


def crop_input(gray128: np.ndarray) -> np.ndarray:
    return np.repeat((gray128.astype(np.float32) / 255.0)[None, None], 3, 1)


class MouthModel:
    def __init__(self, folder: Path):
        folder = Path(folder)
        self.net = cv2.dnn.readNetFromONNX(str(folder / "eat_mouth.onnx"))
        names = json.loads((folder / "classes.json").read_text())["names"]
        self.index = {n: names.index(n) for n in CLASSES}

    def __call__(self, crop128: np.ndarray) -> dict[str, float]:
        self.net.setInput(crop_input(crop128))
        p = self.net.forward().reshape(-1)
        return {n: float(p[i]) for n, i in self.index.items()}


def shared_drinking(folder: Path) -> dict:
    """The 'drinking' section of eating_params.json: {p_cup, use_shared, ...} (empty if none)."""
    f = Path(folder) / "eating_params.json"
    return (json.loads(f.read_text()).get("drinking") or {}) if f.is_file() else {}
