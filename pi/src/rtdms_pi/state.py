"""Immutable reports and synchronized runtime snapshots. Times are monotonic."""

from __future__ import annotations

import threading
import time
from collections.abc import Callable, Mapping
from dataclasses import dataclass, field, replace
from types import MappingProxyType

from dms_fusion import AlertPattern, FusionDecision

from .clock import PhoneClock


def freeze(value: object) -> object:
    if isinstance(value, dict):
        return MappingProxyType({k: freeze(v) for k, v in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(v) for v in value)
    return value


@dataclass(frozen=True)
class FaceReport:
    state: str = "unavailable"
    reasons: tuple[str, ...] = ()
    perclos: float | None = None
    openness: float | None = None
    blink_rate: float | None = None
    closure_ms: float | None = None
    face: bool = False
    camera_covered: bool = False  # pictures arrive but show nothing: lens covered or far too dark
    calibrated: bool | None = None
    calibration: str | None = None
    calibration_step: str | None = None  # the unit's own calibration step, for the phone to follow
    calibration_left_s: float | None = None

    def __post_init__(self) -> None:
        object.__setattr__(self, "reasons", tuple(self.reasons))


@dataclass(frozen=True)
class PhoneReport:
    call: bool = False
    texting: bool = False
    phone_p: float | None = None
    phone_score: float | None = None
    sustained_phone_ms: float | None = None
    eating_drinking: bool = False  # held-object check: hand at the mouth with a cup / food


@dataclass(frozen=True)
class PhysioReport:
    raw: Mapping[str, object]
    t: float  # sample time in Pi monotonic seconds, never refreshed merely by reading latest()

    def __post_init__(self) -> None:
        object.__setattr__(self, "raw", freeze(dict(self.raw)))


@dataclass(frozen=True)
class DecisionSnapshot:
    pattern: AlertPattern = AlertPattern.NONE
    reasons: tuple[str, ...] = ()
    emergency: str | None = None
    episode: int = 0  # alert policy episode: outputs start once per value


@dataclass(frozen=True)
class Snapshot:
    face: FaceReport | None = None
    phone: PhoneReport | None = None
    physio: PhysioReport | None = None
    face_t: float | None = None
    phone_t: float | None = None
    physio_t: float | None = None
    decision: DecisionSnapshot = field(default_factory=DecisionSnapshot)
    fps: float = 0.0
    temp_c: float | None = None
    camera_ok: bool = False
    t: float = 0.0
    # Driving-behaviour report from the vehicle side (today: the CARLA simulator, sim/), frozen.
    vehicle: Mapping[str, object] | None = None
    vehicle_t: float | None = None
    # Car speed from the phone's GPS, in memory only. None = unknown or too old.
    speed_kmh: float | None = None
    speed_t: float | None = None
    slow_since: float | None = None  # start of the current run below PARKED_KMH
    parked: bool = False


PARKED_KMH = 10.0
PARKED_AFTER_S = 5.0
SPEED_STALE_S = 5.0


class RuntimeState:
    def __init__(
        self,
        stale_s: float = 2.0,
        physio_stale_s: float = 10.0,
        clock: Callable[[], float] = time.monotonic,
        phone_clock: PhoneClock | None = None,
        vehicle_stale_s: float = 3.0,
    ) -> None:
        self.stale_s = stale_s
        self.physio_stale_s = physio_stale_s
        self.vehicle_stale_s = vehicle_stale_s
        self.clock = clock
        self._lock = threading.Lock()
        self._data = Snapshot()
        self.phone_clock = phone_clock if phone_clock is not None else PhoneClock(monotonic=clock)
        self._decision_listeners: list[Callable[[DecisionSnapshot], None]] = []

    def update_frame(
        self,
        face: FaceReport | None,
        phone: PhoneReport | None,
        fps: float,
        temp_c: float | None,
        camera_ok: bool,
        t: float,
    ) -> None:
        with self._lock:
            self._data = replace(
                self._data,
                face=face,
                phone=phone,
                face_t=t,
                phone_t=t,
                fps=fps,
                temp_c=temp_c,
                camera_ok=camera_ok,
            )

    def update_vehicle(self, report: Mapping[str, object]) -> None:
        """Latest driving-behaviour report (received now); fusion ignores it once stale."""
        with self._lock:
            frozen = freeze(dict(report))
            assert isinstance(frozen, Mapping)
            self._data = replace(self._data, vehicle=frozen, vehicle_t=self.clock())

    def update_speed(self, kmh: float) -> None:
        with self._lock:
            now, s = self.clock(), self._data
            fresh = s.speed_t is not None and now - s.speed_t <= SPEED_STALE_S
            since = s.slow_since if fresh and s.slow_since is not None else now
            self._data = replace(
                s, speed_kmh=kmh, speed_t=now, slow_since=since if kmh < PARKED_KMH else None
            )

    def update_physio(self, report: PhysioReport | None) -> None:
        with self._lock:
            self._data = replace(self._data, physio=report, physio_t=report.t if report else None)

    def set_decision(self, decision: FusionDecision, episode: int = 0) -> None:
        with self._lock:
            old = self._data.decision
            changed = (old.pattern, old.emergency, old.episode) != (
                decision.pattern, decision.emergency, episode
            )
            current = DecisionSnapshot(
                decision.pattern, tuple(decision.reasons), decision.emergency, episode
            )
            self._data = replace(self._data, decision=current)
            if changed:
                for callback in self._decision_listeners:
                    callback(current)  # enqueue only; never perform transport I/O here

    def subscribe_decisions(self, callback: Callable[[DecisionSnapshot], None]) -> None:
        with self._lock:
            self._decision_listeners.append(callback)

    def unsubscribe_decisions(self, callback: Callable[[DecisionSnapshot], None]) -> None:
        with self._lock:
            self._decision_listeners.remove(callback)

    def snapshot(self) -> Snapshot:
        with self._lock:
            s = self._data
            now = self.clock()
            camera_ok = s.camera_ok and s.face_t is not None and 0 <= now - s.face_t <= self.stale_s
            physio = s.physio
            if physio is not None and not 0 <= now - physio.t <= self.physio_stale_s:
                physio = None
            vehicle_fresh = s.vehicle_t is not None and 0 <= now - s.vehicle_t <= self.vehicle_stale_s
            speed_fresh = s.speed_t is not None and 0 <= now - s.speed_t <= SPEED_STALE_S
            return replace(
                s,
                speed_kmh=s.speed_kmh if speed_fresh else None,
                parked=speed_fresh
                and s.slow_since is not None
                and now - s.slow_since >= PARKED_AFTER_S,
                t=now,
                camera_ok=camera_ok,
                physio=physio,
                face=s.face if camera_ok else None,
                phone=s.phone if camera_ok else None,
                vehicle=s.vehicle if vehicle_fresh else None,
            )

    @property
    def clock_offset_ms(self) -> int | None:
        offset = self.phone_clock.offset_ms
        return None if offset is None else int(offset)
