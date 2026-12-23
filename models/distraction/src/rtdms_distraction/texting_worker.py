"""Single-owner nonblocking adapter for an exported ROI model."""

import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .texting import EMPTY, Texting


class Worker:
    """Call from one producer thread. Busy ticks drop, never queue frames."""

    def __init__(self, model, hz=10):
        self.model = model
        self.period = 1 / hz
        self.state = Texting()
        self.pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="texting")
        self.job = None
        self.due = -float("inf")
        self.generation = None
        self.started = None
        self.failed = 0

    def close(self):
        self.state.reset()
        self.pool.shutdown(wait=False, cancel_futures=True)

    def step(self, t, roi, valid, now=None):
        """Capture and publication clocks share monotonic seconds. Never copy invalid images."""
        now = time.monotonic() if now is None else now
        try:
            if (
                not valid
                or not 0 <= now - t <= self.state.ttl
                or not isinstance(roi, np.ndarray)
                or roi.dtype != np.uint8
                or roi.ndim != 2
                or not roi.size
                or np.ptp(roi) < 8
            ):
                return self.state.reset()
            result = None
            if self.job is not None:
                if self.job.done():
                    job, self.job = self.job, None
                    if self.generation == self.state.generation:
                        score, support = job.result()
                        result = (self.started, score, support)
                elif now - self.started > self.state.ttl:
                    return self.state.reset()
            version = self.state.generation
            out = self.state.step(now, True, result)
            if version != self.state.generation:
                return EMPTY
            if self.job is None and t >= self.due:
                self.started = t
                self.generation = version
                self.job = self.pool.submit(self.model, roi.copy())
                self.due = t + self.period
            return out
        except Exception:
            self.failed += 1
            return self.state.reset()
