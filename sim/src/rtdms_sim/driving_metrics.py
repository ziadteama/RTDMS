"""Driving-behaviour measures of drowsiness / inattention from steering and lane position.

Pure (no CARLA): `DrivingMetrics.update()` takes one sample per tick and, once a second, emits a
`VehicleReport` with scores and a quality flag. Fusion decides what they mean.

  SDLP             standard deviation of lateral lane position over the window (m)
  reversal rate    steering direction changes larger than a gap, per minute
                   (Markkula & Engström 2006 style: local extrema of the steering signal)
  line crossings   a wheel crossing a lane line, per minute (hysteresis, intentional lane
                   changes excluded)
  min TLC          shortest time to line crossing in the window (s)
  speed SD         standard deviation of speed (km/h)

Only "driver" samples count: the driver steering, at >= 40 km/h, not in reverse, and not within
`lane_change_guard_s` of a lane change. Samples where the car steered itself (lane-keep assist,
holding the lane, pulling over) would measure the car, not the driver. The first `baseline_s`
of valid driving is this driver's baseline; SDLP and reversals are also given as ratios to it,
because a gamepad, a wheel and each person differ.

Quality: "calibrating" (baseline not complete), "good", "insufficient" (too few valid samples in
the window), "assisted" (the car was steering for much of the window).
"""

from __future__ import annotations

import math
from collections import deque
from dataclasses import asdict, dataclass


@dataclass(frozen=True, slots=True)
class MetricsConfig:
    window_s: float = 60.0
    report_every_s: float = 1.0
    baseline_s: float = 180.0
    min_speed_kmh: float = 40.0
    min_valid_fraction: float = 0.6  # of the window
    assisted_fraction: float = 0.3  # car steering more than this → quality "assisted"
    reversal_gap: float = 0.01  # normalised steer (≈0.7° road wheel, ~10° steering wheel)
    car_half_width_m: float = 0.95
    line_rearm_m: float = 0.35  # back inside by this much before another crossing counts
    lane_change_guard_s: float = 3.0
    sdlp_floor_m: float = 0.05  # ratios never divide by less than this


@dataclass(frozen=True, slots=True)
class Sample:
    t: float
    offset_m: float  # + = right of lane centre
    lane_key: tuple[int, int]  # (road_id, lane_id), for the log; lane changes come from offset
    lane_width_m: float
    steer: float  # driver's steer, -1..1
    speed_kmh: float
    driver_steering: bool  # False when the car steered itself this tick
    reverse: bool = False


@dataclass(frozen=True, slots=True)
class VehicleReport:
    t: float
    quality: str
    sdlp_m: float | None
    sdlp_ratio: float | None
    reversals_per_min: float | None
    reversal_ratio: float | None
    line_crossings_per_min: float | None
    min_tlc_s: float | None
    speed_sd_kmh: float | None
    valid_fraction: float
    baseline_done: bool

    def to_json(self) -> dict[str, object]:
        d = asdict(self)
        return {k: (round(v, 3) if isinstance(v, float) else v) for k, v in d.items()}


def _sd(xs: list[float]) -> float:
    n = len(xs)
    if n < 2:
        return 0.0
    m = sum(xs) / n
    return math.sqrt(sum((x - m) ** 2 for x in xs) / (n - 1))


def count_reversals(steer: list[float], gap: float) -> int:
    """Direction changes of at least `gap` from the last extremum (the first move only sets
    the direction; it is not a reversal)."""
    if len(steer) < 2:
        return 0
    n, direction = 0, 0
    lo = hi = ext = steer[0]
    for s in steer[1:]:
        if direction == 0:
            lo, hi = min(lo, s), max(hi, s)
            if s - lo >= gap:
                direction, ext = 1, s
            elif hi - s >= gap:
                direction, ext = -1, s
        elif direction == 1:
            if s > ext:
                ext = s
            elif ext - s >= gap:
                n, direction, ext = n + 1, -1, s
        elif s < ext:
            ext = s
        elif s - ext >= gap:
            n, direction, ext = n + 1, 1, s
    return n


class DrivingMetrics:
    def __init__(self, config: MetricsConfig | None = None) -> None:
        self.config = config or MetricsConfig()
        self.samples: deque[Sample] = deque()
        self._valid_time = 0.0
        self._last_t: float | None = None
        self._lane_changed_at: float | None = None
        self._changes: deque[float] = deque()
        self._last_offset: float | None = None
        self._crossed: bool = False
        self._crossings: deque[float] = deque()
        self._last_report_t: float | None = None
        self.baseline_sdlp: float | None = None
        self.baseline_reversals: float | None = None
        self._baseline: list[Sample] = []
        self.report: VehicleReport | None = None

    def _valid(self, s: Sample) -> bool:
        cfg = self.config
        if not s.driver_steering or s.reverse or s.speed_kmh < cfg.min_speed_kmh:
            return False
        return self._lane_changed_at is None or s.t - self._lane_changed_at >= cfg.lane_change_guard_s

    def update(self, s: Sample) -> VehicleReport | None:
        """Feed one tick. Returns a new report once per `report_every_s`, else None."""
        cfg = self.config
        dt = 0.0 if self._last_t is None else max(0.0, s.t - self._last_t)
        self._last_t = s.t
        # A lane change shows as the offset jumping by about a lane width between ticks (the
        # map's road/lane ids also change at every road segment, so they cannot be used).
        if self._last_offset is not None and \
                abs(s.offset_m - self._last_offset) > s.lane_width_m / 2:
            self._lane_changed_at = s.t
            self._changes.append(s.t)
            self._crossed = False  # the crossing that came with it was intentional
            while self._crossings and s.t - self._crossings[-1] < cfg.lane_change_guard_s:
                self._crossings.pop()
        self._last_offset = s.offset_m

        valid = self._valid(s)
        if valid:
            edge = s.lane_width_m / 2 - cfg.car_half_width_m  # wheel on the line beyond this
            if not self._crossed and abs(s.offset_m) > edge:
                self._crossed = True
                self._crossings.append(s.t)
            elif self._crossed and abs(s.offset_m) < edge - cfg.line_rearm_m:
                self._crossed = False
            if self.baseline_sdlp is None:
                self._valid_time += dt
                self._baseline.append(s)
                if self._valid_time >= cfg.baseline_s:
                    self._finish_baseline()
        self.samples.append(s)
        while self.samples and s.t - self.samples[0].t > cfg.window_s:
            self.samples.popleft()
        while self._crossings and s.t - self._crossings[0] > cfg.window_s:
            self._crossings.popleft()
        while self._changes and s.t - self._changes[0] > cfg.window_s + cfg.lane_change_guard_s:
            self._changes.popleft()

        if self._last_report_t is not None and s.t - self._last_report_t < cfg.report_every_s:
            return None
        self._last_report_t = s.t
        self.report = self._make_report(s.t)
        return self.report

    def _finish_baseline(self) -> None:
        b = self._baseline
        span = max(1e-6, b[-1].t - b[0].t)
        self.baseline_sdlp = max(self.config.sdlp_floor_m, _sd([x.offset_m for x in b]))
        rev = count_reversals([x.steer for x in b], self.config.reversal_gap)
        self.baseline_reversals = max(1.0, rev * 60.0 / span)
        self._baseline = []

    def _make_report(self, now: float) -> VehicleReport:
        cfg = self.config
        window = list(self.samples)
        span = (window[-1].t - window[0].t) if len(window) > 1 else 0.0
        valid = [x for x in window if self._valid_flag(x)]
        valid_fraction = len(valid) / len(window) if window else 0.0
        car_steered = sum(1 for x in window if not x.driver_steering) / len(window) if window else 0
        baseline_done = self.baseline_sdlp is not None

        if car_steered > cfg.assisted_fraction:
            quality = "assisted"
        elif not baseline_done:
            quality = "calibrating"
        elif span < cfg.window_s * 0.5 or valid_fraction < cfg.min_valid_fraction:
            quality = "insufficient"
        else:
            quality = "good"

        if len(valid) < 10:
            return VehicleReport(now, quality if quality != "good" else "insufficient", None,
                                 None, None, None, None, None, None, round(valid_fraction, 3),
                                 baseline_done)
        minutes = max(span, 1.0) / 60.0
        sdlp = _sd([x.offset_m for x in valid])
        rev = count_reversals([x.steer for x in valid], cfg.reversal_gap) / minutes
        tlc = self._min_tlc(valid)
        return VehicleReport(
            t=now,
            quality=quality,
            sdlp_m=sdlp,
            sdlp_ratio=sdlp / self.baseline_sdlp if self.baseline_sdlp else None,
            reversals_per_min=rev,
            reversal_ratio=rev / self.baseline_reversals if self.baseline_reversals else None,
            line_crossings_per_min=len(self._crossings) / minutes,
            min_tlc_s=tlc,
            speed_sd_kmh=_sd([x.speed_kmh for x in valid]),
            valid_fraction=round(valid_fraction, 3),
            baseline_done=baseline_done,
        )

    def _valid_flag(self, s: Sample) -> bool:
        """Like `_valid`, but also drops samples just *before* a lane change (the drift into it)."""
        cfg = self.config
        if not s.driver_steering or s.reverse or s.speed_kmh < cfg.min_speed_kmh:
            return False
        return all(abs(s.t - c) >= cfg.lane_change_guard_s for c in self._changes)

    def _min_tlc(self, valid: list[Sample]) -> float | None:
        best = math.inf
        for a, b in zip(valid, valid[1:], strict=False):
            dt = b.t - a.t
            if dt <= 0 or dt > 0.5 or abs(b.offset_m - a.offset_m) > b.lane_width_m / 2:
                continue
            v_lat = (b.offset_m - a.offset_m) / dt
            if abs(v_lat) < 0.05:
                continue
            edge = b.lane_width_m / 2 - self.config.car_half_width_m
            room = edge - b.offset_m if v_lat > 0 else edge + b.offset_m
            if room > 0:
                best = min(best, room / abs(v_lat))
        return None if best == math.inf else min(best, 99.0)
