"""Gamepad / keyboard input → CARLA steer, throttle, brake. Pure: no pygame, no CARLA.

A thumbstick is short and twitchy compared with a wheel, so steering goes through four steps:
deadzone (stick never rests at exactly 0), expo curve (fine control near centre), less lock at
speed (a full stick at 100 km/h must not flip the car) and a low-pass filter (no 1-frame jerks).
A key is all or nothing, so it gets its own shaping: it turns the wheel gradually, up to the
steering that corners at a fixed sideways acceleration (less and less steering with speed).
The same shaping is recorded with every session, because it changes lane-keeping metrics.
"""

from __future__ import annotations

from dataclasses import dataclass, replace


@dataclass(frozen=True, slots=True)
class InputConfig:
    stick_deadzone: float = 0.08
    trigger_deadzone: float = 0.04
    expo: float = 0.6  # 0 = linear, 1 = pure cubic
    full_lock_kmh: float = 20.0  # full steering available up to this speed
    high_speed_kmh: float = 110.0
    high_speed_lock: float = 0.35  # fraction of full lock left at high_speed_kmh
    steer_time_constant_s: float = 0.08
    key_lock: float = 0.6  # a held key at parking speed
    # A held key = key_turn / v² (m/s): the motorway bends at 110 km/h need this much, and with a
    # slower ramp a keyboard driver overcorrects (both tuned in CARLA with a simulated driver).
    key_turn: float = 65.0
    key_ramp_s: float = 0.15  # from centre to full
    key_return_s: float = 0.2  # back to centre after letting go


@dataclass(frozen=True, slots=True)
class RawInput:
    """Stick in -1..1 (right = +), triggers in 0..1 (pressed = 1)."""

    steer: float = 0.0
    throttle: float = 0.0
    brake: float = 0.0
    keys: bool = False  # steer comes from a key: -1, 0 or 1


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


def key_steer_limit(speed_kmh: float, cfg: InputConfig) -> float:
    """What a held steering key asks for at this speed."""
    return min(cfg.key_lock, cfg.key_turn / max(speed_kmh / 3.6, 1.0) ** 2)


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
        stick = _clamp(raw.steer, -1.0, 1.0)
        if raw.keys:
            full = key_steer_limit(speed_kmh, cfg)
            turning = stick * self._steer > 0 or (stick != 0 and self._steer == 0)
            step = full * dt / (cfg.key_ramp_s if turning else cfg.key_return_s)
            self._steer += _clamp(stick * full - self._steer, -step, step)
        else:
            target = expo_curve(deadzone(stick, cfg.stick_deadzone), cfg.expo)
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


class Gearbox:
    """D / R for the driver. Two ways into reverse, both only when the car is (nearly) stopped:

    - the reverse button: R, and the throttle pedal drives backwards;
    - like a game: stop, let go of the brake, press it again. The brake pedal then drives
      backwards and the throttle pedal brakes, then puts it back in D.
    The brake must be let go first, so holding it at a stop never rolls the car back.
    """

    STOPPED_KMH = 4.0

    def __init__(self) -> None:
        self.reverse = False
        self.by_pedal = False  # reverse was asked for with the brake pedal
        self._armed = False  # stopped with the brake let go: the next press means reverse

    def toggle(self, speed_kmh: float) -> bool:
        """The reverse button; False = refused because the car is still moving."""
        if speed_kmh > self.STOPPED_KMH:
            return False
        self.reverse, self.by_pedal, self._armed = not self.reverse, False, False
        return True

    def update(self, raw: RawInput, speed_kmh: float, driver_drives: bool) -> RawInput:
        """The pedals as throttle / brake for the current gear."""
        if not driver_drives:  # the car took over: it must not come back in reverse
            self.reverse = self.by_pedal = self._armed = False
            return raw
        slow = speed_kmh <= self.STOPPED_KMH
        if not self.reverse:
            if not slow or raw.throttle > 0.1:
                self._armed = False
            elif raw.brake < 0.1:
                self._armed = True
            elif self._armed and raw.brake > 0.3:
                self.reverse, self.by_pedal, self._armed = True, True, False
        elif self.by_pedal and slow and raw.throttle > 0.1:
            self.reverse = self.by_pedal = False
        if self.by_pedal:
            return replace(raw, throttle=raw.brake, brake=raw.throttle)
        return raw
