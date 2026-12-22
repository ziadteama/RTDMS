"""Phone held in the hand, for the live stream: stream.py --held-phone (off by default).

The phone box detector runs 2.5 times a second beside the other checks, and half as often while it
sees no phone: the checks it skips count as "no phone", so the rule stays the same. ON when a phone
scores >= 0.50 in 60 % of the last 5 s; OFF at 30 %. A phone lying clearly away from both visible
wrists does not count. No face: the flag is false, and the window survives a gap of up to 1 s.

Timing was chosen on the 10 SynDD development drivers (Subsystems/Phone In Hand Timing.md).
"""

from __future__ import annotations

import time

import cv2
import numpy as np

from .config import SmoothingConfig
from .simple_rules import away_from_hands
from .smoothing import BehaviourSmoother

PHONE_P = 0.50
WRIST_CONF = 0.3
IDLE_S = 0.8  # seconds between checks while no phone is in sight
TIMING = SmoothingConfig(window_s=5.0, on_ratio=0.6, off_ratio=0.3, min_coverage=0.5,
                         face_lost_hold_s=1.0)
OFF = {"on": False, "p": None, "ms": 0.0}


class HeldPhone:
    def __init__(self, detector, dt: float = 0.4):
        self.detector = detector
        self.dt = dt  # stream.py raises it when the Pi is hot
        self.last_t = -1e9
        self.seen = False  # the last check found a phone near a hand
        self.smoother = BehaviourSmoother(TIMING)
        self.state: dict = dict(OFF)

    def _due(self, t: float) -> bool:
        busy = self.seen or self.smoother.active
        return not 0 <= t - self.last_t < (self.dt if busy else max(self.dt, IDLE_S)) - 0.005

    def _fill(self, t: float) -> None:
        """The checks skipped since the last one, which saw nothing, count as "no phone"."""
        if not self.seen and t - self.last_t < 2 * IDLE_S:
            k = self.last_t + self.dt
            while k < t - 0.005:
                self.smoother.update(k, False)
                k += self.dt

    def feed(self, t: float, gray: np.ndarray, face: bool, kpts: np.ndarray | None,
             call: bool) -> dict:
        """gray: driver view; kpts: COCO-17 pose in view pixels or None; call: the call alert is
        on, so the driver is already being warned about this phone and the detector can rest."""
        if call:
            self.smoother.reset()
            self.state = dict(OFF)
        elif not face:
            self.smoother.update(t, None)
            self.state = dict(OFF)
        elif self._due(t):
            t0 = time.perf_counter()
            self._fill(t)
            self.last_t = t
            p = max((d.conf for d in self.detector.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
                     if d.cls == "phone" and not away_from_hands(d.box, kpts, WRIST_CONF)),
                    default=0.0)
            self.seen = p > 0
            on = self.smoother.update(t, p >= PHONE_P, p).active
            self.state = {"on": on, "p": round(float(p), 2),
                          "ms": round((time.perf_counter() - t0) * 1000, 1)}
        return self.state
