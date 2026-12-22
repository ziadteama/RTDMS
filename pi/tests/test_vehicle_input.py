"""Driving-behaviour reports from the vehicle side (the CARLA simulator, sim/) reach fusion."""

from __future__ import annotations

import json
from urllib.error import HTTPError
from urllib.request import Request

import pytest
from conftest import Clock, authorized
from dms_fusion import AlertPattern

from rtdms_pi.buzzer import PatternPlayer, RecordingBuzzer
from rtdms_pi.config import RuntimeConfig
from rtdms_pi.http_debug import DebugServer, vehicle_report
from rtdms_pi.runtime import Runtime
from rtdms_pi.sources import NullPhysioSource, ScriptedFrameSource
from rtdms_pi.state import RuntimeState

WEAVING = {
    "quality": "good",
    "sdlp_m": 0.7,
    "sdlp_ratio": 4.3,
    "reversals_per_min": 9.0,
    "reversal_ratio": 1.2,
    "line_crossings_per_min": 0.0,
    "min_tlc_s": 1.1,
    "speed_sd_kmh": 2.0,
}


def test_vehicle_report_validation() -> None:
    assert vehicle_report({**WEAVING, "extra": "dropped"}) == {
        **{k: float(v) if not isinstance(v, str) else v for k, v in WEAVING.items()}
    }
    assert vehicle_report({"quality": "calibrating"})["sdlp_m"] is None
    for bad in (
        {},
        {"quality": "great"},
        [],
        {"quality": "good", "sdlp_m": "x"},
        {"quality": "good", "sdlp_m": True},
        {"quality": "good", "sdlp_m": float("nan")},
    ):
        with pytest.raises(ValueError):
            vehicle_report(bad)


def test_vehicle_report_goes_stale(clock: Clock) -> None:
    state = RuntimeState(clock=clock)
    state.update_vehicle(WEAVING)
    assert state.snapshot().vehicle is not None
    clock.advance(3.01)
    assert state.snapshot().vehicle is None


def test_weaving_alone_raises_an_alert_and_stops_when_stale(clock: Clock) -> None:
    state = RuntimeState(clock=clock)
    runtime = Runtime(
        ScriptedFrameSource([]),
        NullPhysioSource(),
        PatternPlayer(RecordingBuzzer(), autostart=False),
        state,
        clock,
    )
    state.update_vehicle(WEAVING)
    runtime.tick()
    d = state.snapshot().decision
    assert d.pattern is AlertPattern.REPEATED and "vehicle weaving" in d.reasons
    clock.advance(3.5)
    runtime.tick()
    assert state.snapshot().decision.pattern is AlertPattern.NONE
    runtime.stop()


def test_low_quality_report_changes_nothing(clock: Clock) -> None:
    state = RuntimeState(clock=clock)
    runtime = Runtime(
        ScriptedFrameSource([]),
        NullPhysioSource(),
        PatternPlayer(RecordingBuzzer(), autostart=False),
        state,
        clock,
    )
    state.update_vehicle({**WEAVING, "quality": "assisted"})
    runtime.tick()
    assert state.snapshot().decision.pattern is AlertPattern.NONE
    runtime.stop()


def test_post_vehicle_endpoint(owner) -> None:
    state = RuntimeState()
    player = PatternPlayer(RecordingBuzzer(), autostart=False)
    server = DebugServer(
        state, player, RuntimeConfig(host="127.0.0.1", http_port=0, simulator=True), owner
    )
    server.start()
    base = f"http://127.0.0.1:{server.port}/vehicle"
    try:
        req = Request(base, data=json.dumps(WEAVING).encode(), method="POST")
        with authorized(req, timeout=2) as response:
            assert json.load(response) == {"ok": True}
        assert state.snapshot().vehicle is not None
        assert state.snapshot().vehicle["sdlp_ratio"] == 4.3  # type: ignore[index]
        for body in (b"{}", b'{"quality":"good","sdlp_m":"wide"}', b"[]", b"nope", b"x" * 2000):
            with pytest.raises(HTTPError) as error:
                authorized(Request(base, data=body, method="POST"), timeout=2)
            assert error.value.code == 400
    finally:
        server.stop()
        player.close()


def test_crash_report_raises_the_crash_emergency_then_clears(clock: Clock) -> None:
    from rtdms_pi.clock import PhoneClock
    from rtdms_pi.payloads import alert_payload

    assert vehicle_report({"quality": "insufficient", "crash": True})["crash"] is True
    assert "crash" not in vehicle_report({"quality": "good", "crash": False})
    with pytest.raises(ValueError):
        vehicle_report({"quality": "good", "crash": 1})
    state = RuntimeState(clock=clock)
    runtime = Runtime(
        ScriptedFrameSource([]),
        NullPhysioSource(),
        PatternPlayer(RecordingBuzzer(), autostart=False),
        state,
        clock,
    )
    state.update_vehicle(vehicle_report({"quality": "insufficient", "crash": True}))
    runtime.tick()
    d = state.snapshot().decision
    assert d.pattern is AlertPattern.MAX and d.emergency == "crash"
    assert alert_payload(d, clock(), PhoneClock())["emergency"] == "crash"
    clock.advance(3.5)  # the sim stops flagging the crash; the report goes stale
    runtime.tick()
    assert state.snapshot().decision.emergency is None
    runtime.stop()
