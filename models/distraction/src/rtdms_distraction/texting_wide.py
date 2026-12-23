"""Offline wide-mirror texting candidate. Reports only; fusion owns alerts."""

import hashlib
from math import isfinite
from pathlib import Path

import numpy as np

from .texting import Texting

SHAPE = (192, 256)
CONTRAST = 8
GAP = 0.25  # matches scripts/texting_smooth.GAP and Texting.ttl


def clean(x):
    x[..., 177:192, 100:240] = 112
    return x


def predict(net, frames):
    x = (clean(frames.copy()).astype(np.float32) / 255 - 0.45) / 0.225
    logits = np.asarray(net.run(None, {"grey": x[:, None]})[0])
    if logits.shape != (len(frames), 8) or not np.isfinite(logits).all():
        raise ValueError("nonfinite output")
    q = np.exp(logits - logits.max(1, keepdims=True))
    return q[:, 1:3].sum(1) / q.sum(1)


class WideTexting:
    """uint8 192x256 grey mirror crop, explicit validity, pinned ONNX SHA."""

    def __init__(self, model, sha256, high, dwell, alpha=1.0):
        import onnxruntime as ort

        if not 0 < alpha <= 1:
            raise ValueError("alpha")
        blob = Path(model).read_bytes()
        if hashlib.sha256(blob).hexdigest() != sha256:
            raise ValueError("model checksum mismatch")
        cfg = ort.SessionOptions()
        cfg.intra_op_num_threads = 1
        cfg.inter_op_num_threads = 1
        self.net = ort.InferenceSession(blob, cfg, providers=["CPUExecutionProvider"])
        self.state = Texting(high=high, low=high * 0.6, dwell=dwell)
        self.alpha = float(alpha)
        self.smooth = self.seen = None

    def _smooth(self, now, p, ok):
        """One causal EMA tick. Same reset rules as scripts/texting_smooth.ema."""
        finite_now = isfinite(now)
        good = bool(ok) and finite_now and isfinite(p)
        if (not good) or (self.seen is not None and (now <= self.seen or now - self.seen > GAP)):
            self.smooth = None
        if not good:
            self.seen = now if finite_now else None
            return None
        held = self.smooth
        self.smooth = p if held is None else self.alpha * p + (1.0 - self.alpha) * held
        self.seen = now
        return self.smooth

    def _drop(self, now):
        try:
            self._smooth(float(now), float("nan"), False)
        except (TypeError, ValueError, OverflowError):
            self.smooth = self.seen = None
        return self.state.reset()

    def step(self, now, crop, valid):
        if valid is not True:
            return self._drop(now)
        try:
            now = float(now)
            if (
                not isinstance(crop, np.ndarray)
                or crop.shape != SHAPE
                or crop.dtype != np.uint8
                or np.ptp(crop) < CONTRAST
            ):
                return self._drop(now)
            raw = float(predict(self.net, crop[None])[0])
            score = self._smooth(now, raw, True)
            if score is None:
                return self.state.reset()
            return self.state.step(now, True, (now, score, True))
        except Exception:
            self.smooth = self.seen = None
            return self.state.reset()
