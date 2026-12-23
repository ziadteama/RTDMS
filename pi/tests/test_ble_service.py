from __future__ import annotations

import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from unittest.mock import patch

import pytest
from conftest import Clock
from dms_fusion import AlertPattern, FusionDecision

from rtdms_pi.ble.contract import CONTRACT_VERSION, validate
from rtdms_pi.ble.gatt import GattWriteRejected
from rtdms_pi.ble.phone_service import PhoneService
from rtdms_pi.ble.uuids import GARMIN_CHAR_UUID, Char
from rtdms_pi.incidents_api import MemoryIncidentSink
from rtdms_pi.payloads import to_json_bytes
from rtdms_pi.sources import ScriptedFrameSource

CONTRACT = Path(__file__).resolve().parents[2] / "contracts/pi-link"


def fixture(name: str) -> dict:
    return json.loads((CONTRACT / f"fixtures/{name}.json").read_text())


def write(service: PhoneService, char: Char, payload: dict) -> None:
    service.port.write(char.uuid, to_json_bytes(payload))


def unlock(service: PhoneService) -> None:
    write(service, Char.AUTH, fixture("auth"))


@pytest.mark.parametrize("char", [Char.SETTINGS, Char.COMMAND, Char.INCIDENT, Char.CLOCK])
def test_auth_gate(service: PhoneService, char: Char) -> None:
    with pytest.raises(GattWriteRejected):
        write(service, char, {})
    with pytest.raises(GattWriteRejected):
        write(service, Char.AUTH, {"token": "wrong" * 4})
    assert not service.auth.authed
    with patch(
        "rtdms_pi.ble.auth.hmac.compare_digest", wraps=__import__("hmac").compare_digest
    ) as cmp:
        unlock(service)
        cmp.assert_called_once()
    service.auth.reset()
    with pytest.raises(GattWriteRejected):
        write(service, char, {})


def test_settings(service: PhoneService) -> None:
    unlock(service)
    write(
        service, Char.SETTINGS, {"sensitivity": "high", "unknown": 3, "detectors": {"phone": False}}
    )
    full = json.loads(service.port.read(Char.SETTINGS.uuid))
    assert full["eye_closure_s"] == 2.0
    assert full["sensitivity"] == "high" and "unknown" not in full
    assert full["detectors"]["drowsiness"] and not full["detectors"]["phone"]
    write(service, Char.SETTINGS, {"eye_closure_s": 99})
    assert service.settings.read() == full
    assert service.stats.bad_writes == 1


@pytest.mark.parametrize(
    "raw",
    [
        b"{",
        b"[]",
        b"null",
        b"\xff",
        b'{"phone_ms":NaN}',
        b'{"phone_ms":true}',
        b'{"phone_ms":1e999}',
    ],
)
def test_invalid_dropped(service: PhoneService, raw: bytes) -> None:
    unlock(service)
    service.port.write(Char.CLOCK.uuid, raw)
    assert service.stats.bad_writes == 1
    assert service.state.clock_offset_ms is None


@pytest.mark.parametrize(
    "raw",
    [
        b"{",
        b"[]",
        b"null",
        b"\xff",
        b'{"token": 123}',
        b'{"token": "short"}',
        b'{"invalid_field": "test"}',
    ],
)
def test_auth_invalid_json_or_schema_rejected(service: PhoneService, raw: bytes) -> None:
    with pytest.raises(GattWriteRejected):
        service.port.write(Char.AUTH.uuid, raw)
    assert not service.auth.authed
    assert service.stats.bad_writes >= 1


def test_auth_gate_ttl(service: PhoneService, clock: Clock) -> None:
    service.auth._clock = clock
    unlock(service)
    assert service.auth.authed
    clock.advance(100.0)
    assert service.auth.authed
    # Authenticated write touches/refreshes TTL
    write(service, Char.SETTINGS, {"sensitivity": "low"})
    clock.advance(250.0)
    assert service.auth.authed
    clock.advance(60.0)  # > 300 s since last write
    assert not service.auth.authed
    with pytest.raises(GattWriteRejected):
        write(service, Char.SETTINGS, {"sensitivity": "normal"})


def test_command_and_failures(service: PhoneService) -> None:
    unlock(service)
    write(service, Char.COMMAND, fixture("command"))
    assert json.loads(service.port.notifications[-1][1]) == fixture("command_result")
    service.player.step()
    assert ("play", 1200, 0.15) in service.player.backend.events
    source = ScriptedFrameSource([])
    service.start_calibration = source.start_calibration
    write(service, Char.COMMAND, {"cmd": "calibrate"})
    assert source.calibration_calls == 1
    write(service, Char.COMMAND, {"cmd": "reset", "id": "r"})
    assert json.loads(service.port.notifications[-1][1]) == {
        "ok": False, "id": "r", "error": "command failed"}  # no source wired: bounded failure
    service.reset_drowsiness = source.reset_drowsiness
    write(service, Char.COMMAND, {"cmd": "reset", "id": "r"})
    assert source.reset_calls == 1
    assert json.loads(service.port.notifications[-1][1]) == {"ok": True, "id": "r"}
    calls = []
    service.on_command = lambda cmd, body: calls.append(cmd)
    write(service, Char.COMMAND, {"cmd": "restart"})
    write(service, Char.COMMAND, {"cmd": "shutdown"})
    assert calls == ["restart", "shutdown"]

    def fail(cmd: str, body: dict[str, Any]) -> None:
        raise RuntimeError("sensitive details")

    service.on_command = fail
    write(service, Char.COMMAND, {"cmd": "restart", "id": "c2"})
    assert json.loads(service.port.notifications[-1][1]) == {
        "ok": False,
        "id": "c2",
        "error": "command failed",
    }
    count = len(service.port.notifications)
    write(service, Char.COMMAND, {"cmd": "unknown"})
    assert service.stats.bad_writes == 1 and len(service.port.notifications) == count


def test_incident_clock(service: PhoneService, clock: Clock) -> None:
    unlock(service)
    write(service, Char.CLOCK, fixture("clock"))
    offset = int(clock() * 1000) - fixture("clock")["phone_ms"]
    assert service.state.clock_offset_ms == offset
    write(service, Char.INCIDENT, fixture("incident_request"))
    result = json.loads(service.port.notifications[-1][1])
    assert result == {"ok": True, "id": "2026-11-20T15-40-02-400Z"}
    assert validate("incident_response", result) == result
    write(service, Char.INCIDENT, fixture("incident_request"))
    assert json.loads(service.port.notifications[-1][1]) == result
    assert service.incidents.items[result["id"]]["pi_crash_ms"] == int(clock() * 1000)


def test_sink_thread_safety() -> None:
    sink = MemoryIncidentSink()
    with ThreadPoolExecutor(max_workers=8) as pool:
        ids = list(pool.map(lambda _: sink.report(fixture("incident_request"), 0), range(40)))
    assert len(set(ids)) == len(sink.items) == 1


def test_read_without_auth_and_budget(service: PhoneService) -> None:
    service.state.set_decision(FusionDecision(AlertPattern.MAX, ["眼" * 400] * 10))
    for char in (Char.ALERT, Char.STATUS, Char.PHYSIO, Char.HEALTH, Char.SETTINGS):
        raw = service.port.read(char.uuid)
        assert validate(char.name.lower(), json.loads(raw)) is not None
        if char != Char.SETTINGS:
            assert len(raw) <= (512 if char == Char.HEALTH else 240)
    assert CONTRACT_VERSION == 1 == fixture("health")["contract"]


@pytest.mark.parametrize("name", [p.stem for p in (CONTRACT / "fixtures").glob("*.json")])
def test_all_fixtures(name: str) -> None:
    assert validate(name, fixture(name)) == fixture(name)


@pytest.mark.parametrize(
    "char,name",
    [
        (Char.AUTH, "auth"),
        (Char.SETTINGS, "settings"),
        (Char.COMMAND, "command"),
        (Char.INCIDENT, "incident_request"),
        (Char.CLOCK, "clock"),
    ],
)
def test_write_fixtures(service: PhoneService, char: Char, name: str) -> None:
    unlock(service)
    write(service, char, fixture(name))
    assert service.stats.bad_writes == 0


@pytest.mark.asyncio
async def test_disconnect_and_subscribe(service: PhoneService) -> None:
    port = service.port
    await port.start("RTDMS-Pi")
    port.connect()
    port.subscribe(Char.ALERT.uuid)
    unlock(service)
    service.notifier.step()
    assert len(port.delivered) == 1
    port.disconnect()
    assert not service.auth.authed and port.advertising
    port.connect()
    with pytest.raises(GattWriteRejected):
        write(service, Char.CLOCK, fixture("clock"))
    assert len(port.characteristics) == 12
    assert port.characteristics[GARMIN_CHAR_UUID].props == {"write", "write_no_response"}
    await port.stop()


def test_contract_resolution_and_cache(monkeypatch: Any, tmp_path: Path) -> None:
    from rtdms_pi.ble import contract

    monkeypatch.setenv("RTDMS_CONTRACT_DIR", str(CONTRACT))
    assert contract.contract_dir() == CONTRACT
    monkeypatch.setenv("RTDMS_CONTRACT_DIR", str(tmp_path / "missing"))
    with pytest.raises(FileNotFoundError):
        contract._validators.cache_clear()
        with patch.object(Path, "is_dir", lambda p: False):
            contract.contract_dir()
    monkeypatch.setenv("RTDMS_CONTRACT_DIR", str(CONTRACT))
    contract._validators.cache_clear()
    assert validate("auth", fixture("auth")) == fixture("auth")
    with patch.object(Path, "read_text", side_effect=AssertionError("schema reloaded")):
        assert validate("clock", {"phone_ms": 1000}) == {"phone_ms": 1000}
    contract._validators.cache_clear()


@pytest.mark.asyncio
async def test_run_ble_injected_incident_sink(tmp_path: Path) -> None:
    import asyncio

    from rtdms_pi.ble.server import run_ble
    from rtdms_pi.buzzer import PatternPlayer, SilentBuzzer
    from rtdms_pi.config import RuntimeConfig
    from rtdms_pi.runtime import Runtime
    from rtdms_pi.sources import NullPhysioSource, ScriptedFrameSource
    from rtdms_pi.state import RuntimeState

    class CustomSink:
        def __init__(self) -> None:
            self.reported = False

        def report(
            self, req: dict[str, Any], clock_offset: int | None = None, **kwargs: Any
        ) -> str:
            self.reported = True
            return "custom-id"

    custom_sink = CustomSink()
    config = RuntimeConfig(state_dir=tmp_path)
    state = RuntimeState()
    player = PatternPlayer(SilentBuzzer())
    runtime = Runtime(ScriptedFrameSource([]), NullPhysioSource(), player, state)
    stop = asyncio.Event()
    stop.set()
    await run_ble(config, runtime, stop, fake=True, incidents=custom_sink)


@pytest.mark.parametrize("body", [{"cmd": "calibrate"}, {"cmd": "calibrate", "profile": None}])
def test_camera_calibration(service: PhoneService, body: dict) -> None:
    source = ScriptedFrameSource([])
    service.start_calibration = source.start_calibration
    service.apply_phone_calibration = source.apply_phone_calibration
    unlock(service)
    write(service, Char.COMMAND, {**body, "id": "camera"})
    assert source.calibration_calls == 1
    assert source.phone_profiles == []
    assert json.loads(service.port.notifications[-1][1]) == {"ok": True, "id": "camera"}


def test_phone_calibration_fixture(service: PhoneService) -> None:
    source = ScriptedFrameSource([])
    service.apply_phone_calibration = source.apply_phone_calibration
    unlock(service)
    profile = fixture("phone_calibration")
    write(service, Char.COMMAND, {"cmd": "calibrate", "profile": profile, "id": "phone"})
    assert source.phone_profiles == [profile]
    assert source.calibration_calls == 0
    assert json.loads(service.port.notifications[-1][1]) == {"ok": True, "id": "phone"}


@pytest.mark.parametrize(
    ("error", "reason"),
    [
        (ValueError("quality poor"), "quality poor"),
        (ValueError("x" * 100), "x" * 64),
        (ValueError(""), "invalid profile"),
        (RuntimeError("private details"), "command failed"),
    ],
)
def test_phone_calibration_failure(service: PhoneService, error: Exception, reason: str) -> None:
    from rtdms_pi.config import RuntimeConfig
    from rtdms_pi.sources import StreamPipelineSource

    class Shared:
        def submit_phone_calibration(self, profile: dict) -> None:
            raise error

    source = StreamPipelineSource(RuntimeConfig())
    source.shared = Shared()
    service.apply_phone_calibration = source.apply_phone_calibration
    unlock(service)
    profile = {**fixture("phone_calibration"), "quality": "poor"}
    write(service, Char.COMMAND, {"cmd": "calibrate", "profile": profile, "id": "bad"})
    assert json.loads(service.port.notifications[-1][1]) == {
        "ok": False, "id": "bad", "error": reason,
    }
    assert service.stats.bad_writes == 0


@pytest.mark.asyncio
async def test_run_ble_calibration_wiring(tmp_path: Path) -> None:
    import asyncio

    from rtdms_pi.ble.fake_gatt import FakeGatt
    from rtdms_pi.ble.server import run_ble
    from rtdms_pi.buzzer import PatternPlayer, SilentBuzzer
    from rtdms_pi.config import RuntimeConfig
    from rtdms_pi.pairing import load_or_create_token
    from rtdms_pi.runtime import Runtime
    from rtdms_pi.sources import NullPhysioSource
    from rtdms_pi.state import RuntimeState

    token = load_or_create_token(tmp_path / "token")
    profile = fixture("phone_calibration")

    class Central(FakeGatt):
        async def start(self, name: str) -> None:
            await super().start(name)
            self.write(Char.AUTH.uuid, to_json_bytes({"token": token}))
            self.write(Char.COMMAND.uuid, to_json_bytes({"cmd": "calibrate"}))
            self.write(
                Char.COMMAND.uuid, to_json_bytes({"cmd": "calibrate", "profile": profile})
            )

    source = ScriptedFrameSource([])
    player = PatternPlayer(SilentBuzzer(), autostart=False)
    runtime = Runtime(source, NullPhysioSource(), player, RuntimeState())
    stop = asyncio.Event()
    stop.set()
    port = Central()
    try:
        await run_ble(RuntimeConfig(state_dir=tmp_path), runtime, stop, port=port)
        assert source.calibration_calls == 1
        assert source.phone_profiles == [profile]
        results = [
            json.loads(raw) for uuid, raw in port.notifications if uuid == Char.RESULT.uuid
        ]
        assert results == [{"ok": True}, {"ok": True}]
    finally:
        player.close()


def test_open_mode_accepts_writes_without_auth(service: PhoneService) -> None:
    service.auth.open_mode = True
    assert service.auth.authed
    write(service, Char.COMMAND, fixture("command"))
    # an auth write with an empty or any token is a harmless no-op
    service.port.write(Char.AUTH.uuid, b'{"token": ""}')
    service.port.write(Char.AUTH.uuid, b"garbage")
    service.on_disconnect()
    assert service.auth.authed


def test_token_mode_is_default_and_still_rejects(service: PhoneService) -> None:
    assert not service.auth.open_mode
    with pytest.raises(GattWriteRejected):
        write(service, Char.COMMAND, fixture("command"))
    with pytest.raises(GattWriteRejected):
        service.port.write(Char.AUTH.uuid, b'{"token": ""}')


def test_open_flag_and_env(monkeypatch: Any) -> None:
    from rtdms_pi.config import RuntimeConfig

    monkeypatch.delenv("RTDMS_BLE_OPEN", raising=False)
    assert RuntimeConfig.from_args([]).ble_open is False
    assert RuntimeConfig.from_args(["--ble-open"]).ble_open is True
    monkeypatch.setenv("RTDMS_BLE_OPEN", "1")
    assert RuntimeConfig.from_args([]).ble_open is True


@pytest.mark.asyncio
async def test_run_ble_open_mode_warns(tmp_path: Path, caplog: Any) -> None:
    import asyncio

    from rtdms_pi.ble.server import run_ble
    from rtdms_pi.buzzer import PatternPlayer, SilentBuzzer
    from rtdms_pi.config import RuntimeConfig
    from rtdms_pi.runtime import Runtime
    from rtdms_pi.sources import NullPhysioSource, ScriptedFrameSource
    from rtdms_pi.state import RuntimeState

    runtime = Runtime(
        ScriptedFrameSource([]), NullPhysioSource(), PatternPlayer(SilentBuzzer()), RuntimeState()
    )
    stop = asyncio.Event()
    stop.set()
    caplog.set_level("WARNING")
    await run_ble(RuntimeConfig(state_dir=tmp_path, ble_open=True), runtime, stop, fake=True)
    assert "BLE open mode: no token required (dev only)" in caplog.text
    caplog.clear()
    await run_ble(RuntimeConfig(state_dir=tmp_path), runtime, stop, fake=True)
    assert "open mode" not in caplog.text


def test_clock_write_puts_payload_t_in_phone_time(service: PhoneService, clock: Clock) -> None:
    """Pi monotonic (~100 s) and phone epoch (~1.8e9 s) differ; payload t must be phone time."""
    unlock(service)
    phone_ms = fixture("clock")["phone_ms"]
    write(service, Char.CLOCK, {"phone_ms": phone_ms})
    clock.advance(2.5)
    for char in (Char.ALERT, Char.PHYSIO):
        body = json.loads(service.port.read(char.uuid))
        assert body["t_src"] == "phone"
        assert body["t"] == pytest.approx(phone_ms / 1000 + 2.5, abs=0.01)
