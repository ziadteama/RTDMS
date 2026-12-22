"""Phone GPS speed: quiet only when surely parked, never for drowsiness, off unless enabled."""

from __future__ import annotations

import pytest
from conftest import Clock
from dms_fusion import AlertPattern

from rtdms_pi.buzzer import PatternPlayer, RecordingBuzzer
from rtdms_pi.config import RuntimeConfig
from rtdms_pi.runtime import Runtime
from rtdms_pi.sources import NullPhysioSource, ScriptedFrameSource
from rtdms_pi.state import FaceReport, PhoneReport, RuntimeState


def pattern(
    clock: Clock,
    speeds: list[float],
    *,
    face: str = "alert",
    call: bool = False,
    wait: float = 0.0,
    enabled: bool = True,
    vehicle: bool = False,
) -> AlertPattern:
    """Decision after one speed write per second, then `wait` seconds without any."""
    state = RuntimeState(clock=clock)
    runtime = Runtime(ScriptedFrameSource([]), NullPhysioSource(),
                      PatternPlayer(RecordingBuzzer(), autostart=False), state, clock,
                      parked_quiet=enabled)
    for kmh in speeds:
        clock.advance(1.0)
        state.update_speed(kmh)
    clock.advance(wait)
    if vehicle:
        state.update_vehicle({"quality": "calibrating"})
    state.update_frame(FaceReport(state=face, face=True), PhoneReport(call=call),
                       20.0, 50.0, True, clock())
    runtime.tick()
    return state.snapshot().decision.pattern


PARKED = [0.0] * 6


def test_parked_silences_phone_and_looking_away_only(clock: Clock) -> None:
    assert pattern(clock, PARKED, call=True) is AlertPattern.NONE
    assert pattern(clock, PARKED, face="distracted") is AlertPattern.NONE
    assert pattern(clock, PARKED, face="drowsy", call=True) is AlertPattern.REPEATED


@pytest.mark.parametrize("speeds,wait", [
    ([], 0.0),  # never told
    ([0.0] * 5, 0.0),  # slow for only 4 s
    ([0.0] * 6 + [10.0], 0.0),  # moving off
    ([60.0] * 6, 0.0),
    (PARKED, 5.1),  # GPS lost
])
def test_anything_else_behaves_as_before(clock: Clock, speeds: list[float], wait: float) -> None:
    assert pattern(clock, speeds, call=True, wait=wait) is AlertPattern.CONTINUOUS
    assert pattern(clock, speeds, face="distracted", wait=wait) is AlertPattern.SHORT_BEEP


def test_a_gap_restarts_the_parked_count(clock: Clock) -> None:
    state = RuntimeState(clock=clock)
    state.update_speed(0.0)
    clock.advance(20.0)
    state.update_speed(0.0)
    assert not state.snapshot().parked and state.snapshot().speed_kmh == 0.0
    clock.advance(5.0)
    assert state.snapshot().parked


def test_off_by_default_and_ignored_while_the_simulator_drives(clock: Clock) -> None:
    assert RuntimeConfig.from_args([]).parked_quiet is False
    assert RuntimeConfig.from_args(["--parked-quiet"]).parked_quiet is True
    assert pattern(clock, PARKED, call=True, enabled=False) is AlertPattern.CONTINUOUS
    assert pattern(clock, PARKED, call=True, vehicle=True) is AlertPattern.CONTINUOUS
