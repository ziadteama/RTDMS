"""Causal texting signal. Model reports only, fusion owns alerts."""

from dataclasses import dataclass
from math import isfinite

EMPTY = (False, None)


@dataclass
class Texting:
    high: float = 0.75
    low: float = 0.45
    dwell: float = 0.5
    ttl: float = 0.25
    since: float | None = None
    last: float | None = None
    clock: float | None = None
    score: float | None = None
    active: bool = False
    generation: int = 0

    def reset(self):
        self.generation += 1
        self.last = self.since = self.clock = self.score = None
        self.active = False
        return EMPTY

    def step(self, now, valid, result=None):
        """None means unsampled tick. Completed sample = (capture, score, support)."""
        try:
            if not valid or not isfinite(now) or (self.clock is not None and now <= self.clock):
                return self.reset()
            self.clock = now
            if result is None:
                if self.last is None:
                    return EMPTY
                if now - self.last > self.ttl:
                    return self.reset()
                return self.active, self.score
            t, score, supported = result
            if not (0 <= now - t <= self.ttl and 0 <= score <= 1) or not isinstance(
                supported, bool
            ):
                return self.reset()
            if self.last is not None:
                if t <= self.last:
                    return self.reset()
                if t - self.last > self.ttl:
                    self.active = False
                    self.since = None
            self.last = t
            self.score = float(score)
            if not supported or score < self.low:
                self.active = False
                self.since = None
            elif not self.active:
                if score < self.high:
                    self.since = None
                elif self.since is None:
                    self.since = t
                self.active = bool(self.since is not None and t - self.since >= self.dwell)
            return self.active, self.score
        except (ValueError, TypeError, OverflowError):
            return self.reset()
