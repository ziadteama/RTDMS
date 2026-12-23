"""Phone held in the hand, for the live stream: stream.py --held-phone (off by default).

The phone box detector runs 2.5 times a second beside the other checks, and half as often while it
sees no phone: the checks it skips count as "no phone", so the rule stays the same. ON when a phone
scores >= 0.40 in 60 % of the last 3 s; OFF at 30 %. A phone lying clearly away from both visible
wrists does not count. Looking down at a phone hides the face, so the checks go on for FACE_LOST_S
after the last face while the pose still sees a body. After that the flag is false.

Timing was chosen on the 10 SynDD development drivers (Subsystems/Phone In Hand Timing.md). It was
0.50 over 5 s until 23 Dec 2026: slower, and on our camera a held phone often scores 0.40-0.49.
"""

from __future__ import annotations

import time

import cv2
import numpy as np

from .config import SmoothingConfig
from .simple_rules import away_from_hands
from .smoothing import BehaviourSmoother

PHONE_P = 0.40
WRIST_CONF = 0.3
IDLE_S = 0.8  # seconds between checks while no phone is in sight
FACE_LOST_S = 10.0  # keep checking this long without a face
TIMING = SmoothingConfig(window_s=3.0, on_ratio=0.6, off_ratio=0.3, min_coverage=0.5,
                         face_lost_hold_s=1.0)
OFF = {"on": False, "p": None, "ms": 0.0, "box": None}


class HeldPhone:
    def __init__(self, detector, dt: float = 0.4):
        self.detector = detector
        self.dt = dt  # stream.py raises it when the Pi is hot
        self.last_t = self.face_t = -1e9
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
        if face:
            self.face_t = t
        watch = face or (kpts is not None and 0 <= t - self.face_t <= FACE_LOST_S)
        if call:
            self.smoother.reset()
            self.state = dict(OFF)
        elif not watch:
            self.smoother.update(t, None)
            self.state = dict(OFF)
        elif self._due(t):
            t0 = time.perf_counter()
            self._fill(t)
            self.last_t = t
            best = max((d for d in self.detector.detect(cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR))
                        if d.cls == "phone" and not away_from_hands(d.box, kpts, WRIST_CONF)),
                       key=lambda d: d.conf, default=None)
            p = 0.0 if best is None else best.conf
            self.seen = p > 0
            on = self.smoother.update(t, p >= PHONE_P, p).active
            self.state = {"on": on, "p": round(float(p), 2),
                          "ms": round((time.perf_counter() - t0) * 1000, 1),
                          "box": None if best is None else best.box}
        return self.state

    def draw(self, frame: np.ndarray) -> None:
        """Red box and score on the phone of the last check, before the alert too."""
        s = self.state
        if s["box"] is None:
            return
        b, red = s["box"], (0, 0, 255)
        p1, p2 = (int(b.x1), int(b.y1)), (int(b.x2), int(b.y2))
        cv2.rectangle(frame, p1, p2, red, 2)
        cv2.putText(frame, f"phone {s['p']:.2f}", (p1[0], max(14, p1[1] - 6)), 0, 0.6, red, 2,
                    cv2.LINE_AA)
