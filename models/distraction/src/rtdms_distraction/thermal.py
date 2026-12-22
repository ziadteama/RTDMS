"""Frame pacing and heat-driven load shedding for the live Pi stream (scripts/stream.py).

The Pi 5 throttles at 80 C, which slows every model at once. Backing off earlier, in a chosen
order, keeps the eyes first: the phone, drinking and live-view work slows down, and the face model
stays above its 15 fps floor at every level.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Load:
    name: str
    max_fps: float  # cap on processed camera frames (the face model runs on every one)
    action_dt: float  # seconds between phone classifier runs
    pose_dt: float  # seconds between pose runs (drinking check)
    stream_fps: float  # live view, only while somebody watches
    phone_dt: float  # seconds between phone box detector runs (--held-phone)


LEVELS = (
    Load("normal", 30.0, 0.15, 0.15, 10.0, 0.4),
    Load("warm", 18.0, 0.20, 0.25, 6.0, 0.6),
    Load("hot", 16.0, 0.30, 0.40, 4.0, 1.0),
)
ENTER_C = (72.0, 78.0)  # temperature that enters "warm" / "hot"
COOL_C = 4.0  # and how far below it the unit must cool to leave again


class LoadGovernor:
    def __init__(self) -> None:
        self.level = 0

    def update(self, temp_c: float | None) -> Load:
        """Latest CPU temperature -> what to run. An unknown temperature changes nothing."""
        if temp_c is not None:
            while self.level < len(ENTER_C) and temp_c >= ENTER_C[self.level]:
                self.level += 1
            while self.level and temp_c < ENTER_C[self.level - 1] - COOL_C:
                self.level -= 1
        return LEVELS[self.level]


class Pacer:
    """Drops camera frames so that at most `fps` per second are processed, evenly over time."""

    def __init__(self) -> None:
        self._due: float | None = None

    def take(self, t: float, fps: float) -> bool:
        if self._due is not None and t < self._due - 0.002:  # camera timestamps jitter
            return False
        period = 1.0 / fps
        # Keep the rhythm, but never "catch up" after a stall with a burst of frames.
        self._due = max(self._due + period, t) if self._due is not None else t + period
        return True
