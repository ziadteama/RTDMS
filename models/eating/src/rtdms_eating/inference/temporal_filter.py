"""Timestamp-based smoothing for three trained classes.

UNCERTAIN is produced only by this filter. It masks the underlying activity
without erasing it, except when an evidence gap resets the filter.
"""

from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from math import expm1, isfinite
from types import MappingProxyType

from rtdms_eating import CLASSES

ACTIVITIES = CLASSES[1:]
Probabilities = tuple[float, float, float]


@dataclass(frozen=True)
class FilterParams:
    ema_tau_s: float = 0.4
    enter: Mapping[str, float] = field(default_factory=lambda: dict.fromkeys(ACTIVITIES, 0.6))
    exit: Mapping[str, float] = field(default_factory=lambda: dict.fromkeys(ACTIVITIES, 0.35))
    min_on_s: float = 0.6
    min_off_s: float = 0.8
    switch_min_s: float = 0.8
    stale_s: float = 0.5
    reset_gap_s: float = 2.0
    warmup_s: float = 0.3
    uncertain_max_p: float = 0.45
    enabled_activities: tuple[str, ...] = ACTIVITIES

    def __post_init__(self) -> None:
        enabled = tuple(self.enabled_activities)
        if any(name not in ACTIVITIES for name in enabled) or len(set(enabled)) != len(enabled):
            raise ValueError("enabled_activities must contain distinct activity names")
        object.__setattr__(self, "enabled_activities", enabled)
        for name in (
            "ema_tau_s",
            "min_on_s",
            "min_off_s",
            "switch_min_s",
            "stale_s",
            "reset_gap_s",
            "warmup_s",
        ):
            value = getattr(self, name)
            if type(value) not in (int, float) or not isfinite(value) or value < 0:
                raise ValueError(f"{name} must be finite and nonnegative")
        if not 0 <= self.uncertain_max_p <= 1:
            raise ValueError("uncertain_max_p must be in [0, 1]")
        if self.enter.keys() != set(ACTIVITIES) or self.exit.keys() != set(ACTIVITIES):
            raise ValueError("enter and exit require EATING and DRINKING thresholds")
        for name in ACTIVITIES:
            if not 0 <= self.exit[name] < self.enter[name] <= 1:
                raise ValueError(f"{name}: thresholds must satisfy 0 <= exit < enter <= 1")
        object.__setattr__(self, "enter", MappingProxyType(dict(self.enter)))
        object.__setattr__(self, "exit", MappingProxyType(dict(self.exit)))


@dataclass(frozen=True)
class Transition:
    t: float
    from_state: str
    to_state: str
    confidence: float


@dataclass(frozen=True)
class FilterOutput:
    state: str
    confidence: float
    smoothed: Probabilities
    state_since: float
    transition: Transition | None


class TemporalFilter:
    """Use elapsed time between valid samples for EMA and evidence timers.

    Missing or stale evidence interrupts pending dwell timers. Warm-up is
    required initially and after a reset. A zero EMA time constant uses the
    current valid sample directly.

    For state decisions and NORMAL confidence, add disabled activity mass to
    NORMAL and exclude disabled classes from the top-class comparison. The
    raw EMA vector and its maximum still drive the UNCERTAIN confidence gate.
    """

    def __init__(self, params: FilterParams | None = None) -> None:
        self.params = params if params is not None else FilterParams()
        self._disabled_indices = tuple(
            CLASSES.index(name) for name in ACTIVITIES if name not in self.params.enabled_activities
        )
        self._t: float | None = None
        self._state = "UNCERTAIN"
        self._state_since: float | None = None
        self._reset()

    def _reset(self) -> None:
        self._last_valid: float | None = None
        self._warm_since: float | None = None
        self._warmed = False
        self._ema: Probabilities = (0.0, 0.0, 0.0)
        self._activity = "NORMAL"
        self._candidate: str | None = None
        self._candidate_since = 0.0
        self._below_since: float | None = None

    def _advance(self, t: float, top: str) -> None:
        p = self.params
        active = self._activity
        candidate = (
            top
            if top in p.enabled_activities
            and top != active
            and self._ema[CLASSES.index(top)] >= p.enter[top]
            else None
        )
        if candidate != self._candidate:
            self._candidate, self._candidate_since = candidate, t
        dwell = p.min_on_s if active == "NORMAL" else p.switch_min_s
        if candidate is not None and t - self._candidate_since + 1e-12 >= dwell:
            self._activity = candidate
            self._candidate = self._below_since = None
            return
        if active in ACTIVITIES and self._ema[CLASSES.index(active)] < p.exit[active]:
            if self._below_since is None:
                self._below_since = t
            if t - self._below_since + 1e-12 >= p.min_off_s:
                self._activity = "NORMAL"
                self._candidate = self._below_since = None
        else:
            self._below_since = None

    def update(
        self, t: float, probs: Sequence[float] | None, quality_ok: bool = True
    ) -> FilterOutput:
        if not isfinite(t) or (self._t is not None and t <= self._t):
            raise ValueError("timestamps must be finite and strictly increasing")
        sample = None
        if probs is not None and quality_ok:
            values = tuple(map(float, probs))
            if len(values) != 3 or any(not 0 <= x <= 1 for x in values):
                raise ValueError("expected three finite probabilities in [0, 1]")
            sample = (values[0], values[1], values[2])

        p = self.params
        dt = t - self._last_valid if self._last_valid is not None else float("inf")
        if self._last_valid is not None and dt > p.reset_gap_s:
            self._reset()
        if sample is None or dt > p.stale_s:
            self._candidate = self._below_since = None
            if not self._warmed:
                self._warm_since = None

        if sample is not None:
            if self._last_valid is None or p.ema_tau_s == 0:
                self._ema = sample
            else:
                alpha = -expm1(-dt / p.ema_tau_s)
                a, b, c = (old + alpha * (new - old) for old, new in zip(self._ema, sample))
                self._ema = (a, b, c)
            self._last_valid = t
            if self._warm_since is None:
                self._warm_since = t
            self._warmed = self._warmed or t - self._warm_since + 1e-12 >= p.warmup_s

        confidence = max(self._ema)
        normal = self._ema[0] + sum(self._ema[i] for i in self._disabled_indices)
        if sample is not None:
            decision = (normal, *self._ema[1:])
            top = max(
                (i for i in range(len(CLASSES)) if i not in self._disabled_indices),
                key=decision.__getitem__,
            )
            self._advance(t, CLASSES[top])
        state = "UNCERTAIN"
        if (
            self._last_valid is not None
            and t - self._last_valid <= p.stale_s
            and self._warmed
            and confidence >= p.uncertain_max_p
        ):
            state = self._activity
            confidence = normal if state == "NORMAL" else self._ema[CLASSES.index(state)]

        transition = None
        if state != self._state:
            transition = Transition(t, self._state, state, confidence)
        if transition is not None or self._state_since is None:
            self._state_since = t
        self._state, self._t = state, t
        return FilterOutput(state, confidence, self._ema, self._state_since, transition)
