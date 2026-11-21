"""Shared timestamp sampling for offline training, replay and live inference."""

from dataclasses import dataclass
from math import isfinite

import numpy as np

FEATURE_DIM = 576
FEATURE_NAME = "features"
_TIME_EPS = 1e-8


@dataclass(frozen=True)
class WindowSpec:
    T: int = 16
    step_s: float = 0.2

    def __post_init__(self):
        if type(self.T) is not int or self.T < 1 or not isfinite(self.step_s) or self.step_s <= 0:
            raise ValueError("Expected positive integer T and positive finite step_s")

    @property
    def span(self) -> float:
        return (self.T - 1) * self.step_s

    def indices(
        self, times: np.ndarray, end: float, *, stream_start: float | None = None
    ) -> np.ndarray | None:
        """Sample sorted timestamps, preferring the earlier frame on an exact tie."""
        if not len(times):
            return None
        first = times[0] if stream_start is None else stream_start
        if end - self.span < first - _TIME_EPS:
            return None
        targets = end - self.step_s * np.arange(self.T - 1, -1, -1)
        right = np.searchsorted(times, targets).clip(0, len(times) - 1)
        left = (right - 1).clip(min=0)
        indices = np.where(
            abs(times[left] - targets) <= abs(times[right] - targets) + _TIME_EPS,
            left,
            right,
        )
        if np.any(abs(times[indices] - targets) > self.step_s / 2 + _TIME_EPS):
            return None
        return indices


def softmax(logits: np.ndarray) -> np.ndarray:
    exp = np.exp(logits - logits.max(axis=-1, keepdims=True))
    return exp / exp.sum(axis=-1, keepdims=True)
