"""Eating for the live stream: stream.py --held --eating (off by default).

Information only: it never raises an alert. BiteTracker (eating.py) says when a hand-at-mouth
moment is due a verdict, and the model judges it on one background thread, so the camera loop
never waits for it. A bite turns the flag on for 20 s; two separate bites within 60 s are a meal.
While the driver is on the phone or drinking (veto), new bites do not count.
"""

from __future__ import annotations

import math
import sys
import time
from concurrent.futures import ThreadPoolExecutor

import numpy as np

from .eating import BiteTracker, crop

HOLD_S = 20.0  # on for this long after the latest bite
MEAL_S = 60.0
SAME_S = 3.0  # the pose can lose a hand for a moment: bites closer than this are one bite
CANCEL_S = 5.0  # a cup or phone seen this soon after a bite: it was no bite
JUMP_S = 5.0  # a larger step in time, or any step back, starts over


class EatingFlag:
    """Bite verdicts -> on / meal. Everything expires by the time asked about."""

    def __init__(self):
        self.reset()

    def reset(self) -> None:
        self.last = -math.inf  # latest bite
        self.visit = None  # when the hand of the latest bite reached the mouth
        self.moments: list[float] = []  # bites that count towards a meal

    def verdict(self, at: float, p: float, threshold: float, visit: float) -> None:
        """at: when the judged window was due; visit: when the hand reached the mouth. A hand that
        stays there is judged several times but is one bite."""
        if p < threshold:
            return
        new = visit != self.visit and at - self.last >= SAME_S
        self.last, self.visit = at, visit
        if new:
            self.moments = [m for m in self.moments if at - m <= MEAL_S] + [at]

    def cancel(self, t: float) -> None:
        """A cup or phone is at the face: drop the bite it was taken for, keep the earlier ones."""
        self.moments = [m for m in self.moments if t - m > CANCEL_S]
        self.last, self.visit = max(self.moments, default=-math.inf), None

    def on(self, t: float) -> bool:
        return t - self.last < HOLD_S

    def meal(self, t: float) -> bool:
        return sum(t - m <= MEAL_S for m in self.moments) >= 2


def _timed(judge, x: np.ndarray, pictures: list) -> tuple[float, float]:
    t0 = time.perf_counter()
    p = float(judge(x, pictures))
    return p, (time.perf_counter() - t0) * 1000


class EatingLive:
    def __init__(self, judge):
        self.judge = judge
        self.pool = ThreadPoolExecutor(max_workers=1)
        self.job = None  # (future, due time, hand visit) of the running verdict
        self.dropped = 0
        self.error: str | None = None  # set once; no more judging after it
        self.judge_ms: float | None = None
        self.last_t: float | None = None
        self.flag = EatingFlag()
        self._reset()

    def _reset(self) -> None:
        self.tracker = BiteTracker()
        self.flag.reset()
        self.p: float | None = None
        if self.job is not None:  # still occupies the thread, but its answer no longer applies
            self.job = (self.job[0], None, None)
        self.state = dict(on=False, meal=False, p=None, near=False, ms=0.0, judge_ms=None,
                          onset=False)

    def _collect(self, veto: bool) -> None:
        if self.job is None or not self.job[0].done():
            return
        (future, due, visit), self.job = self.job, None
        try:
            p, ms = future.result()
        except Exception as e:  # noqa: BLE001 - an information-only check must not stop the stream
            self.error = f"{type(e).__name__}: {e}"[:120]
            self.flag.reset()
            self.p = None
            print(f"[stream] eating stopped: {self.error}", file=sys.stderr, flush=True)
            return
        self.judge_ms = round(ms, 1)
        if veto or due is None:
            return
        if not math.isfinite(p):
            self.flag.reset()
            self.p = None
            return
        self.p = p
        self.flag.verdict(due, p, self.judge.threshold, visit)

    def feed(self, t: float, gray: np.ndarray, lm, kp, mouth, fh, veto: bool) -> dict:
        """Call once per fresh pose sample. gray: driver view; lm, kp, mouth in view pixels;
        veto: a phone or drinking alert is on."""
        t0 = time.perf_counter()
        if self.last_t is not None and not 0 <= t - self.last_t <= JUMP_S:
            self._reset()
        self.last_t = t
        was_on = self.state["on"]
        self._collect(veto)
        if veto:
            self.flag.cancel(t)
            self.p = None
        # Cropped on every sample: the model needs the pictures from before the hand arrived.
        picture = crop(gray, mouth, fh) if mouth is not None and fh and fh > 1 else None
        visit = self.tracker.start  # the tracker forgets it when the hand leaves
        due = self.tracker.step(t, mouth, fh, lm, kp, extra=picture)
        if due and not veto and self.error is None:
            if self.job is not None:
                self.dropped += 1
            else:
                x, pictures = self.tracker.window()
                self.job = (self.pool.submit(_timed, self.judge, x, pictures), t, visit)
        on = self.flag.on(t)
        self.state = dict(on=on, meal=self.flag.meal(t),
                          p=None if self.p is None else round(self.p, 2),
                          near=bool(self.tracker.near),
                          ms=round((time.perf_counter() - t0) * 1000, 1),
                          judge_ms=self.judge_ms, onset=on and not was_on)
        return self.state

    def close(self) -> None:
        self.pool.shutdown(wait=False, cancel_futures=True)
