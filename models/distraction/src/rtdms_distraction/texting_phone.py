"""Experimental, opt-in joint model for offline CPU replay. No alert control."""

from math import isfinite

import numpy as np

from .texting_wide import CONTRAST, SHAPE, WideTexting, clean


def scores(outputs):
    a, heat = outputs
    if a.ndim != 2 or a.shape[1] != 8 or heat.shape != (len(a), 1, 24, 32):
        raise ValueError("shape")
    if not (np.isfinite(a).all() and np.isfinite(heat).all()):
        raise ValueError("nonfinite")
    a = np.exp(a - a.max(axis=1, keepdims=True))
    return a[:, 1:3].sum(1) / a.sum(1), 1 / (1 + np.exp(-np.clip(heat.max((1, 2, 3)), -60, 60)))


class PhoneTexting(WideTexting):
    """Requires an externally verified, current driver face and a calibrated grey crop."""

    def __init__(self, model, sha256, high, dwell, scale):
        if not (0 < scale <= 1 and 0 < high <= 1 and isfinite(dwell) and dwell > 0):
            raise ValueError("operating point")
        super().__init__(model, sha256, high, dwell)
        if [o.name for o in self.net.get_outputs()] != ["action", "heatmap"]:
            raise ValueError("wrong model")
        self.scale = scale

    def step(self, now, crop, valid):
        try:
            if (
                valid is not True
                or not isfinite(now)
                or not isinstance(crop, np.ndarray)
                or crop.shape != SHAPE
                or crop.dtype != np.uint8
                or np.ptp(crop) < CONTRAST
            ):
                return self.state.reset()
            x = (clean(crop.copy()).astype(np.float32) / 255 - 0.45) / 0.225
            action, phone = scores(self.net.run(None, {"grey": x[None, None]}))
            if len(action) != 1:
                return self.state.reset()
            score = float(action[0]) * min(1.0, float(phone[0]) / self.scale)
            return self.state.step(now, True, (now, score, True))
        except Exception:
            return self.state.reset()
