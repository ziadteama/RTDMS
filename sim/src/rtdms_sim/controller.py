"""Gamepad / keyboard input → CARLA steer, throttle, brake. Pure: no pygame, no CARLA.

A thumbstick is short and twitchy compared with a wheel, so steering goes through four steps:
deadzone (stick never rests at exactly 0), expo curve (fine control near centre), less lock at
speed (a full stick at 100 km/h must not flip the car) and a low-pass filter (no 1-frame jerks).
The same shaping is recorded with every session, because it changes lane-keeping metrics.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class InputConfig:
    stick_deadzone: float = 0.08
    trigger_deadzone: float = 0.04
    expo: float = 0.6  # 0 = linear, 1 = pure cubic
    full_lock_kmh: float = 20.0  # full steering available up to this speed
    high_speed_kmh: float = 110.0
    high_speed_lock: float = 0.35  # fraction of full lock left at high_speed_kmh
    steer_time_constant_s: float = 0.08


@dataclass(frozen=True, slots=True)
class RawInput:
    """Stick in -1..1 (right = +), triggers in 0..1 (pressed = 1)."""

    steer: float = 0.0
    throttle: float = 0.0
    brake: float = 0.0


@dataclass(frozen=True, slots=True)
class Controls:
    steer: float  # -1..1, CARLA convention: right = +
    throttle: float  # 0..1
    brake: float  # 0..1


def _clamp(x: float, lo: float, hi: float) -> float:
    return max(lo, min(hi, x))


def deadzone(x: float, dz: float) -> float:
    """Zero inside the deadzone, then rescaled so the output still reaches ±1."""
    m = abs(x)
    if m <= dz:
        return 0.0
    return _clamp((m - dz) / (1.0 - dz), 0.0, 1.0) * (1 if x > 0 else -1)


def expo_curve(x: float, expo: float) -> float:
    return (1.0 - expo) * x + expo * x**3


def steer_lock(speed_kmh: float, cfg: InputConfig) -> float:
    """Max steering fraction at this speed: 1 at low speed, falling linearly to high_speed_lock."""
    if speed_kmh <= cfg.full_lock_kmh:
        return 1.0
    span = cfg.high_speed_kmh - cfg.full_lock_kmh
    t = _clamp((speed_kmh - cfg.full_lock_kmh) / span, 0.0, 1.0)
    return 1.0 - t * (1.0 - cfg.high_speed_lock)


def stick_for(steer: float, speed_kmh: float, cfg: InputConfig) -> float:
    """Inverse of the static shaping: the stick position that asks for `steer` (scripted
    drivers use it). Clamped to ±1 when the speed limit makes `steer` unreachable."""
    lo, hi = 0.0, 1.0
    want = abs(steer)
    if want <= 0.0:
        return 0.0
    lock = steer_lock(speed_kmh, cfg)
    for _ in range(40):
        mid = (lo + hi) / 2
        if expo_curve(deadzone(mid, cfg.stick_deadzone), cfg.expo) * lock < want:
            lo = mid
        else:
            hi = mid
    return hi if steer > 0 else -hi


class InputShaper:
    """Turns raw input into controls; holds the steering filter state between ticks."""

    def __init__(self, config: InputConfig | None = None) -> None:
        self.config = config or InputConfig()
        self._steer = 0.0

    def reset(self) -> None:
        self._steer = 0.0

    def update(self, raw: RawInput, speed_kmh: float, dt: float) -> Controls:
        cfg = self.config
        target = expo_curve(deadzone(_clamp(raw.steer, -1.0, 1.0), cfg.stick_deadzone), cfg.expo)
        target *= steer_lock(speed_kmh, cfg)
        alpha = (
            1.0
            if cfg.steer_time_constant_s <= 0
            else _clamp(dt / (cfg.steer_time_constant_s + dt), 0.0, 1.0)
        )
        self._steer += alpha * (target - self._steer)
        return Controls(
            steer=_clamp(self._steer, -1.0, 1.0),
            throttle=deadzone(_clamp(raw.throttle, 0.0, 1.0), cfg.trigger_deadzone),
            brake=deadzone(_clamp(raw.brake, 0.0, 1.0), cfg.trigger_deadzone),
        )
