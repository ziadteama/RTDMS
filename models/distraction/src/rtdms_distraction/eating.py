"""Eating for the IR camera: bites at the mouth + chewing, kept apart from drinking.

The drinking check (scripts/held_live.py, models/held_v1) is NOT changed. This module only reads
the same hand-at-the-mouth geometry and adds its own evidence:

- **Bite**: one hand-at-the-mouth visit (consecutive pose samples with the hand within K face
  heights of the mouth, gaps <= `visit_gap_s`) in which the eating mouth model (eat_mouth: food /
  cup / empty) saw food more often than a cup. A visit with more cup samples is a **sip**.
- **Chewing**: rules.ChewingDetector on the face mesh (0.8-2.5 Hz jaw rhythm, lips mostly
  closed). Drinking and yawning do not chew.
- **Episode ON**: `min_bites` bites within `bite_window_s`, or one bite and chewing within
  `chew_after_s` after it. OFF when no bite for `off_after_s` and no chewing for `chew_off_s`.
  No new episode while the last visit was a sip.

Overlap with drinking (`resolve`): at most one of the two is reported; what the eating model saw
in the current (or last, <= 10 s old) hand-at-the-mouth visit decides. The current drinking model
counts food as an object, so without this a bite also raises DRINKING.

Like every model here, this reports state + evidence; fusion owns the final alert policy.
"""

from __future__ import annotations

from collections import deque
from dataclasses import asdict, dataclass, fields


@dataclass
class EatingParams:
    p_food: float = 0.5  # sample counts as food when P(food) >= this ...
    margin: float = 0.15  # ... and P(food) - P(cup) >= this
    p_cup: float = 0.5  # sample counts as cup when P(cup) >= this and P(cup) > P(food)
    visit_gap_s: float = 1.0  # a hand-at-mouth visit tolerates misses this long
    min_bites: int = 2
    bite_window_s: float = 20.0
    chew_after_s: float = 6.0
    off_after_s: float = 15.0
    chew_off_s: float = 5.0

    @classmethod
    def from_dict(cls, d: dict | None) -> EatingParams:
        names = {f.name for f in fields(cls)}
        return cls(**{k: v for k, v in (d or {}).items() if k in names})


@dataclass
class _Visit:
    start: float
    last: float
    food: int = 0
    cup: int = 0


class EatingRule:
    """Pure state machine. Feed one call per pose sample (near / class scores) and the latest
    chewing verdict; times in seconds, increasing."""

    def __init__(self, params: EatingParams | None = None):
        self.p = params or EatingParams()
        self.visit: _Visit | None = None
        self.bites: deque[float] = deque()
        self.last_bite: float | None = None
        self.last_sip: float | None = None
        self.last_chew: float | None = None
        self.on = False

    def _close_visit(self) -> None:
        v, self.visit = self.visit, None
        if v is None:
            return
        if v.food > v.cup:
            self.bites.append(v.last)
            self.last_bite = v.last
        elif v.cup > 0:
            self.last_sip = v.last

    def update(self, t: float, near: bool, p_food: float | None = None,
               p_cup: float | None = None, chewing: bool = False,
               phone_on: bool = False) -> dict:
        p = self.p
        near = near and not phone_on
        if self.visit is not None and t - self.visit.last > p.visit_gap_s:
            self._close_visit()
        if near:
            if self.visit is None:
                self.visit = _Visit(t, t)
            self.visit.last = t
            pf, pc = p_food or 0.0, p_cup or 0.0
            if pf >= p.p_food and pf - pc >= p.margin:
                self.visit.food += 1
            elif pc >= p.p_cup and pc > pf:
                self.visit.cup += 1
        elif self.visit is not None:  # hand left the mouth: the visit is decided now
            self._close_visit()
        if chewing:
            self.last_chew = t
        while self.bites and t - self.bites[0] > p.bite_window_s:
            self.bites.popleft()

        sip_last = self.last_sip is not None and (
            self.last_bite is None or self.last_sip > self.last_bite)
        chew_after_bite = (self.last_bite is not None and self.last_chew is not None
                           and 0 <= self.last_chew - self.last_bite <= p.chew_after_s)
        onset = False
        if not self.on:
            if not sip_last and (len(self.bites) >= p.min_bites or chew_after_bite):
                self.on = onset = True
        else:
            no_bite = self.last_bite is None or t - self.last_bite > p.off_after_s
            no_chew = self.last_chew is None or t - self.last_chew > p.chew_off_s
            if (no_bite and no_chew) or sip_last:
                self.on = False
        return dict(t=t, eating=self.on, onset=onset, bites=len(self.bites), chewing=bool(chewing),
                    last_bite=self.last_bite, last_sip=self.last_sip,
                    visit=None if self.visit is None else
                    {"food": self.visit.food, "cup": self.visit.cup})

    def params(self) -> dict:
        return asdict(self.p)


def resolve(drinking_on: bool, eating: dict | None, recent_s: float = 10.0) -> tuple[bool, bool]:
    """(drinking, eating) to report: never both.

    What the eating model saw at the mouth decides: the visit in progress if it has food or cup
    samples, else the latest finished visit (bite or sip) within `recent_s`. Food -> drinking is
    held back (the drinking model counts food as an object, so it fires on bites, often before
    eating has confirmed); cup -> eating is held back. With no such evidence: drinking as is, and
    if both are on, drinking (the validated check) wins."""
    eating_on = bool(eating and eating.get("eating"))
    if eating is None:
        return drinking_on, False
    recent = None
    visit = eating.get("visit") or {}
    if visit.get("food", 0) or visit.get("cup", 0):
        recent = "bite" if visit.get("food", 0) > visit.get("cup", 0) else "sip"
    else:
        now = eating.get("t")
        bite, sip = eating.get("last_bite"), eating.get("last_sip")
        last = max(((x, k) for x, k in ((bite, "bite"), (sip, "sip")) if x is not None),
                   default=None)
        if last is not None and (now is None or now - last[0] <= recent_s):
            recent = last[1]
    if recent == "bite":
        return False, eating_on
    if recent == "sip":
        return drinking_on, False
    return drinking_on, eating_on and not drinking_on
