"""Minimal-risk manoeuvre: signal, change lanes right until the rightmost driving lane, move to its
right edge, brake to a stop (user decision 2: stop in the rightmost lane, not the shoulder).

Pure planning and control maths; `autodrive.py` measures the world and applies the commands.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from enum import StrEnum


class Phase(StrEnum):
    SIGNAL = "signalling"
    CHANGE_LANE = "changing lane"
    EDGE = "moving to lane edge"
    BRAKE = "braking"
    DONE = "stopped"


@dataclass(frozen=True, slots=True)
class PulloverConfig:
    signal_s: float = 2.0  # indicate before the first move
    change_speed_kmh: float = 60.0  # speed for lane changes
    edge_speed_kmh: float = 40.0
    slow_decel: float = 1.5  # m/s², easing down before the stop
    stop_decel: float = 2.0  # m/s², the final stop
    settle_s: float = 2.0  # time in a lane before the next change
    rightmost_confirm_s: float = 1.0  # "no lane to the right" must hold this long
    min_move_speed_mps: float = 2.0  # slower than this at the start: just stop in place
    yield_after_s: float = 3.0  # right lane blocked this long: slow down to let traffic pass
    yield_speed_kmh: float = 25.0
    give_up_after_s: float = 25.0  # still blocked: stop in the current lane (hazards on)
    car_half_width_m: float = 1.0
    edge_margin_m: float = 0.3  # gap kept to the lane's right line


@dataclass(frozen=True, slots=True)
class PulloverInputs:
    speed_mps: float
    lanes_to_right: int  # driving lanes, same direction, to the right of the current one
    right_lane_clear: bool
    lane_width_m: float
    lateral_error_m: float  # car position minus the commanded path, signed (+ = right)


@dataclass(frozen=True, slots=True)
class PulloverCommand:
    phase: Phase
    lane_shift: int  # 0 = follow this lane, 1 = steer into the lane on the right
    edge_offset_m: float  # path offset right of the lane centre
    target_speed_mps: float
    right_blinker: bool
    done: bool = False


def ramp(current: float, goal: float, max_step: float) -> float:
    if goal < current:
        return max(goal, current - max_step)
    return min(goal, current + max_step)


class PulloverPlanner:
    def __init__(self, config: PulloverConfig | None = None) -> None:
        self.config = config or PulloverConfig()
        self.phase = Phase.SIGNAL
        self._t0 = self._last_t = self._settled_since = 0.0
        self._v = 0.0
        self._changing_from: int | None = None
        self._zero_since: float | None = None
        self._blocked_since: float | None = None
        self.gave_up = False  # stopped in a middle lane: the right lane never cleared
        self._edge = 0.0

    @property
    def edge_offset_m(self) -> float:
        return self._edge

    def start(self, now: float, speed_mps: float) -> None:
        self.phase, self._t0, self._last_t = Phase.SIGNAL, now, now
        self._settled_since, self._v, self._changing_from, self._edge = now, speed_mps, None, 0.0
        self._zero_since = self._blocked_since = None
        self.gave_up = False
        if speed_mps < self.config.min_move_speed_mps:  # already (nearly) stopped, e.g. in a
            self.phase = Phase.BRAKE  # jam: crossing lanes from standstill is not safer

    def update(self, now: float, x: PulloverInputs) -> PulloverCommand:
        cfg = self.config
        dt = max(0.0, now - self._last_t)
        self._last_t = now
        shift = 0

        if self.phase is Phase.SIGNAL and now - self._t0 >= cfg.signal_s:
            self.phase = Phase.CHANGE_LANE
        if self.phase is Phase.CHANGE_LANE:
            if self._changing_from is not None:
                if x.lanes_to_right < self._changing_from:  # arrived in the next lane
                    self._changing_from, self._settled_since = None, now
                else:
                    shift = 1
            if self._changing_from is None:
                if x.lanes_to_right == 0:  # must hold: map glitches at junctions read 0 briefly
                    if self._zero_since is None:
                        self._zero_since = now
                    if now - self._zero_since >= cfg.rightmost_confirm_s:
                        self.phase = Phase.EDGE
                else:
                    self._zero_since = None
                    if x.right_lane_clear and now - self._settled_since >= cfg.settle_s:
                        self._changing_from, shift = x.lanes_to_right, 1
                        self._blocked_since = None
                    elif not x.right_lane_clear:
                        if self._blocked_since is None:
                            self._blocked_since = now
                        if now - self._blocked_since >= cfg.give_up_after_s:
                            self.phase = Phase.BRAKE  # no gap: stop here, hazards on
                            self.gave_up = True
        edge_goal = max(0.0, x.lane_width_m / 2 - cfg.car_half_width_m - cfg.edge_margin_m)
        if self.phase in (Phase.EDGE, Phase.BRAKE, Phase.DONE):
            self._edge = ramp(self._edge, edge_goal, 0.5 * dt)  # 0.5 m/s sideways
            if (
                self.phase is Phase.EDGE
                and self._edge >= edge_goal
                and abs(x.lateral_error_m) < 0.3
            ):
                self.phase = Phase.BRAKE

        if self.phase is Phase.BRAKE:
            self._v = ramp(self._v, 0.0, cfg.stop_decel * dt)
            if self._v == 0.0 and x.speed_mps < 0.3:
                self.phase = Phase.DONE
        elif self.phase is not Phase.DONE:
            goal_kmh = cfg.edge_speed_kmh if self.phase is Phase.EDGE else cfg.change_speed_kmh
            if self._blocked_since is not None and now - self._blocked_since >= cfg.yield_after_s:
                goal_kmh = min(goal_kmh, cfg.yield_speed_kmh)  # let the traffic alongside pass
            self._v = ramp(self._v, min(self._v, goal_kmh / 3.6), cfg.slow_decel * dt)
        else:
            self._v = 0.0

        return PulloverCommand(
            phase=self.phase,
            lane_shift=shift,
            edge_offset_m=self._edge,
            target_speed_mps=self._v,
            right_blinker=self.phase in (Phase.SIGNAL, Phase.CHANGE_LANE, Phase.EDGE),
            done=self.phase is Phase.DONE,
        )


class MovePhase(StrEnum):
    SIGNAL = "signalling right"
    CHANGE = "changing lane"
    WAIT = "waiting for a gap"
    DONE = "in the rightmost lane"


@dataclass(frozen=True, slots=True)
class MoveCommand:
    phase: MovePhase
    lane_shift: int  # 1 = steer into the lane on the right
    right_blinker: bool
    lanes_to_go: int


class RightLaneMover:
    """Keep-right under lane assist (CAPPED): the pull-over's lane-change rules (signal first, one
    lane at a time when the right lane is clear, settle between changes, confirm the rightmost
    lane) without the stop. DONE is kept until `start()`: a lane that appears on the right later
    (an on-ramp) is not one to move into."""

    def __init__(self, config: PulloverConfig | None = None) -> None:
        self.config = config or PulloverConfig()
        self.start(0.0)

    def start(self, now: float) -> None:
        self.phase = MovePhase.SIGNAL
        self._t0 = self._settled_since = now
        self._first = True
        self._changing_from: int | None = None
        self._zero_since: float | None = None

    def update(self, now: float, lanes_to_right: int, right_lane_clear: bool) -> MoveCommand:
        cfg = self.config
        first, self._first = self._first, False
        shift = 0
        if self.phase is not MovePhase.DONE:
            if first and lanes_to_right == 0:
                self.phase = MovePhase.DONE  # already in the rightmost lane: nothing to signal
            if self._changing_from is not None:
                if lanes_to_right < self._changing_from:  # arrived in the next lane
                    self._changing_from, self._settled_since = None, now
                else:
                    shift = 1
            if self._changing_from is None and self.phase is not MovePhase.DONE:
                if lanes_to_right == 0:  # must hold: map glitches at junctions read 0 briefly
                    if self._zero_since is None:
                        self._zero_since = now
                    if now - self._zero_since >= cfg.rightmost_confirm_s:
                        self.phase = MovePhase.DONE
                else:
                    self._zero_since = None
                    if now - self._t0 < cfg.signal_s:
                        self.phase = MovePhase.SIGNAL
                    elif not right_lane_clear:
                        self.phase = MovePhase.WAIT
                    elif now - self._settled_since >= cfg.settle_s:
                        self._changing_from, shift = lanes_to_right, 1
                        self.phase = MovePhase.CHANGE
            elif self._changing_from is not None:
                self.phase = MovePhase.CHANGE
        return MoveCommand(
            self.phase,
            shift,
            self.phase is not MovePhase.DONE,
            0 if self.phase is MovePhase.DONE else lanes_to_right,
        )


def pure_pursuit_steer(
    dx_fwd: float, dy_right: float, wheelbase_m: float, max_steer_rad: float
) -> float:
    """Steer (-1..1, + = right) toward a target given in the car frame (x forward, y right)."""
    ld = math.hypot(dx_fwd, dy_right)
    if ld < 1e-3:
        return 0.0
    alpha = math.atan2(dy_right, dx_fwd)
    delta = math.atan2(2.0 * wheelbase_m * math.sin(alpha), ld)
    return max(-1.0, min(1.0, delta / max_steer_rad))


def stanley_steer(
    heading_err_rad: float,
    cross_track_m: float,
    speed_mps: float,
    max_steer_rad: float,
    k: float = 0.8,
    max_lateral_mps: float = 1.2,
    feedforward_rad: float = 0.0,
) -> float:
    """Stanley lane tracking. heading_err = car yaw - path yaw (+ = pointing right of the path),
    cross_track = car offset from the path (+ = right); feedforward = wheel angle the path's
    curvature needs (+ = right). Returns steer -1..1 (+ = right). Only the correction toward
    the path is limited: the car closes a lateral gap at no more than `max_lateral_mps`
    sideways (gentle lane changes); following the curve is not limited."""
    approach = math.atan2(k * cross_track_m, speed_mps + 1.0)
    limit = math.asin(min(1.0, max_lateral_mps / max(speed_mps, 1e-3)))
    delta = feedforward_rad - heading_err_rad - max(-limit, min(limit, approach))
    return max(-1.0, min(1.0, delta / max_steer_rad))


def speed_command(speed_mps: float, target_mps: float) -> tuple[float, float]:
    """(throttle, brake) to track a target speed. Feed-forward + proportional, tuned in CARLA."""
    if target_mps <= 0.05:
        return 0.0, 1.0 if speed_mps < 0.5 else min(1.0, 0.35 + 0.12 * speed_mps)
    err = target_mps - speed_mps
    if err < -0.8:
        return 0.0, min(1.0, 0.12 * (-err))
    throttle = target_mps / 45.0 + 0.12 * err
    return max(0.0, min(0.85, throttle)), 0.0
