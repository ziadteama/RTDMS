"""Exported interaction probe for mirror development replay. No live caller or actions."""

import hashlib
import json
from pathlib import Path

import cv2
import numpy as np

from .texting import Texting


class ContextProbe:
    """Supply only a calibrated lower-cabin grey ROI and current upstream validity."""

    def __init__(self, folder: Path):
        import onnxruntime as ort

        meta = json.loads((folder / "export.json").read_text())
        model = (folder / "context.onnx").read_bytes()
        if hashlib.sha256(model).hexdigest() != meta["sha256"]:
            raise ValueError("context model checksum mismatch")
        cfg = ort.SessionOptions()
        cfg.intra_op_num_threads = 1
        cfg.inter_op_num_threads = 1
        cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        self.net = ort.InferenceSession(model, cfg, providers=["CPUExecutionProvider"])
        self.contrast = cv2.createCLAHE(clipLimit=2, tileGridSize=(4, 4))
        self.state = Texting(high=0.825, low=0.495, dwell=0.5)

    def infer(self, roi):
        if not isinstance(roi, np.ndarray) or roi.shape != (544, 800) or roi.dtype != np.uint8:
            return None
        view = cv2.resize(roi, (256, 174), interpolation=cv2.INTER_AREA)
        if np.ptp(view) < 8:
            return None
        x = np.pad(self.contrast.apply(view), ((0, 2), (0, 0))).astype(np.float32) / 127.5 - 1
        p, j = self.net.run(None, {"grey": x[None, None]})[0][0]
        if not (0 <= p <= 1 and 0 <= j <= 1):
            return None
        return float(p), float(j)

    def step(self, t, roi, valid):
        # Synchronous development samples only. The Pi requires asynchronous scheduling.
        if valid is not True:
            return self.state.reset()
        try:
            pair = self.infer(roi)
            if pair is None:
                return self.state.reset()
            p, j = pair
            return self.state.step(float(t), True, (float(t), p, j >= 0.25))
        except Exception:
            return self.state.reset()
