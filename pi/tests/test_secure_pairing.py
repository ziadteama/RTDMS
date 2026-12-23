"""FR-UNT-1/2/5/6, FR-ALT-4, THR-1. No hardware or network required."""

import asyncio
import hashlib
import json
import sys
import threading
from types import SimpleNamespace
from unittest.mock import Mock

import pytest
from conftest import TOKEN
from dms_fusion import AlertPattern
from dms_physiology.garmin_rr import RrPacket, encode
from test_ble_service import fixture, unlock, write

from rtdms_pi.ble.auth import AuthGate
from rtdms_pi.ble.contract import validate
from rtdms_pi.ble.gatt import GattWriteRejected
from rtdms_pi.ble.uuids import GARMIN_CHAR_UUID, Char
from rtdms_pi.config import RuntimeConfig
from rtdms_pi.health import HealthProbe
from rtdms_pi.incidents.ring import Entry, FrameRing
from rtdms_pi.incidents.sink import RingIncidentSink
from rtdms_pi.incidents.store import IncidentStore
from rtdms_pi.ownership import Ownership
from rtdms_pi.pair_controls import PairControls
from rtdms_pi.pairing import ALPHABET, derive_psk, main, provision
from rtdms_pi.payloads import to_json_bytes
from rtdms_pi.runtime import Runtime
from rtdms_pi.settings import SettingsStore
from rtdms_pi.sources import FrameResult, ScriptedFrameSource
from rtdms_pi.state import FaceReport


def claim(service, code, secret=TOKEN):
    write(service, Char.AUTH, {"token": code, "claim": True, "owner_secret": secret})
    result = json.loads(service.port.read(Char.AUTH.uuid))
    assert validate("auth_result", result) == result
    return result


def test_migration_restart_and_no_secret_disclosure(tmp_path, clock, service, caplog):
    state = tmp_path / "upgrade"
    state.mkdir()
    legacy = "A" * 32
    (state / "token").write_text(legacy)
    unit = Ownership(state, clock)
    assert not (state / "token").exists()
    code = provision(state)
    assert len(code) == 16 and set(code) <= set(ALPHABET)
    assert not unit.verify(legacy) and not unit.verify(code)
    service.auth = AuthGate(unit, clock=clock)
    unit.open_window()
    assert claim(service, code.lower())["ok"]
    path = state / "owner.sha256"
    assert path.stat().st_mode & 0o777 == 0o600
    assert path.read_text().strip() == hashlib.sha256(TOKEN.encode()).hexdigest()
    assert all(TOKEN.encode() not in f.read_bytes() for f in state.iterdir())
    restarted = Ownership(state, clock)
    assert restarted.verify(TOKEN) and not restarted.open_window()
    assert not restarted.public()["window_open"]
    assert not restarted.verify(legacy)
    with pytest.raises(GattWriteRejected):
        write(service, Char.AUTH, {"token": legacy})
    assert not service.auth.authed
    for secret in (TOKEN, code, legacy):
        assert secret not in caplog.text
        for char in (Char.PAIRING, Char.AUTH):
            assert secret.encode() not in service.port.read(char.uuid)


def test_psk_vector_and_typed_claim(tmp_path, service, clock):
    qr = fixture("qr")
    typed = fixture("auth_claim")
    assert derive_psk(qr["token"]) == derive_psk(typed["token"]) == qr["psk"]
    state = tmp_path / "label"
    state.mkdir()
    (state / "setup_code").write_text(qr["token"])
    unit = Ownership(state, clock)
    assert (state / "wifi_psk").read_text().strip() == qr["psk"]
    service.auth = AuthGate(unit, clock=clock)
    unit.open_window()
    write(service, Char.AUTH, typed)
    assert service.auth.authed


def test_window_cli_expiry_restart_and_public_0c(tmp_path, service, clock, capsys):
    unit = Ownership(tmp_path / "cli", clock)
    service.auth = AuthGate(unit, clock=clock)
    assert Char.PAIRING.uuid.endswith("000c")
    assert service.port.characteristics[Char.PAIRING.uuid].props == {"read"}
    assert json.loads(service.read(Char.PAIRING)) == dict(
        fixture("pairing"), window_open=False, seconds_left=0
    )
    controls = PairControls(unit, None)
    try:
        assert main(["--open-window", "--state-dir", str(unit.state)]) == 0
        assert capsys.readouterr().out == ""
        assert json.loads(service.read(Char.PAIRING)) == fixture("pairing")
        assert not Ownership(unit.state, clock).public()["window_open"]
        clock.advance(59.9)
        assert unit.public()["seconds_left"] == 1
        clock.advance(0.1)
        assert not unit.public()["window_open"]
        assert claim(service, provision(unit.state))["reason"] == "window_closed"
    finally:
        controls.close()


def test_claim_reasons_second_phone_forget_and_repair(service, owner, clock):
    code = provision(owner.state)
    assert claim(service, code, "B" * 32)["reason"] == "owned"
    assert not service.auth.authed
    with pytest.raises(GattWriteRejected):
        write(service, Char.COMMAND, {"cmd": "forget_owner"})
    unlock(service)
    other = AuthGate(owner, clock=clock)
    assert other.accept({"token": TOKEN})
    write(service, Char.COMMAND, {"cmd": "forget_owner"})
    assert json.loads(service.read(Char.AUTH))["ok"]
    assert not other.authed and not service.auth.authed and not owner.verify(TOKEN)
    assert claim(service, code)["reason"] == "window_closed"
    owner.open_window()
    with pytest.raises(GattWriteRejected):
        claim(service, code, "short")
    assert json.loads(service.read(Char.AUTH))["reason"] == "bad_request"
    wrong = ("A" if code[0] != "A" else "B") + code[1:]
    for _ in range(4):
        assert claim(service, wrong)["reason"] == "wrong_code"
    assert claim(service, wrong)["reason"] == "rate_limited"
    assert not owner.public()["window_open"]
    assert claim(service, code)["reason"] == "rate_limited"
    assert owner.open_window()
    assert claim(service, code, "C" * 32)["ok"]
    assert not owner.verify(TOKEN)
    assert service.auth.authed and not owner.public()["window_open"]


def test_button_reset_retires_incidents_and_cancels_pending(tmp_path, service, clock, monkeypatch):
    store = IncidentStore(tmp_path / "incidents")
    callbacks = []
    ring = FrameRing()
    sink = RingIncidentSink(ring, store, scheduler=lambda _, cb: callbacks.append(cb))
    unit = Ownership(tmp_path, clock, retire=sink.retire)
    service.auth = AuthGate(unit)
    unlock(service)
    ring.push(Entry(clock(), 100, b"frame", {}, {}))
    incident = fixture("incident_request")
    folder = store.save_incident(fixture("incident_item")["id"], incident, [])
    (folder / "clip.mp4").write_bytes(b"private")
    (folder / "clip.mp4.tmp").write_bytes(b"temporary")
    sink.report(dict(incident, client_id="pending"))
    button = Mock()
    monkeypatch.setitem(sys.modules, "gpiozero", SimpleNamespace(Button=button))
    controls = PairControls(unit, RuntimeConfig.from_args(["--pairing-pin", "23"]).pairing_pin)
    try:
        button.assert_called_once_with(
            23, pull_up=True, bounce_time=0.08, hold_time=10, hold_repeat=False
        )
        controls.button.when_pressed()
        assert not unit.public()["window_open"]
        controls.button.when_held()
        assert unit.public() == fixture("pairing")
        assert service.read(Char.STATUS) == b"" and not unit.verify(TOKEN)
        callbacks[0]()
        assert len(ring) == 0
        assert not list(store.root.rglob("clip.*"))
        assert list(store.root.rglob("meta.json"))
        assert not store.list_items()
        assert not store.path(folder.name, "meta.json")
        assert claim(service, provision(tmp_path), "Z" * 32)["ok"]
        assert not owner_can_read_old_data(store.root)
    finally:
        controls.close()
    button.return_value.close.assert_called_once()


def owner_can_read_old_data(root):
    store = IncidentStore(root)
    return bool(store.list_items() or store.path(fixture("incident_item")["id"], "meta.json"))


@pytest.mark.asyncio
async def test_claim_io_does_not_block_watch_or_buzzer(tmp_path, service, clock, monkeypatch):
    from rtdms_pi import ownership

    unit = Ownership(tmp_path / "unowned", clock)
    service.auth = AuthGate(unit, clock=clock)
    runtime = Runtime(ScriptedFrameSource([]), service.garmin, service.player, service.state, clock)
    code = provision(unit.state)
    entered, release = threading.Event(), threading.Event()
    original = ownership.atomic_private

    def slow_write(*args):
        entered.set()
        assert release.wait(3)
        original(*args)

    monkeypatch.setattr(ownership, "atomic_private", slow_write)
    try:
        unit.open_window()
        assert claim(service, code)["pending"]
        assert await asyncio.to_thread(entered.wait, 1)
        service.port.write(GARMIN_CHAR_UUID, encode(RrPacket(1, 1000, 72, (830,))))
        assert service.garmin.tracker.received == 1
        runtime.on_frame(
            FrameResult(FaceReport(face=True, state="drowsy"), None, 15, None, True, clock())
        )
        assert service.state.snapshot().decision.pattern is AlertPattern.REPEATED
        service.player.step()
        assert any(event[0] == "play" for event in service.player.backend.events)
        service.notifier.step()
        assert {uuid for uuid, _ in service.port.notifications} == {Char.WATCH_ALERT.uuid}
        release.set()
        await asyncio.wait_for(service.auth._pending, 1)
        assert service.auth.authed and json.loads(service.read(Char.AUTH))["ok"]
    finally:
        release.set()
        runtime.stop()


def test_category_sensitivity_partial_validation_and_persistence(tmp_path, service):
    unlock(service)
    service.settings = SettingsStore(tmp_path / "settings.json")
    values = fixture("settings")["category_sensitivity"]
    for category, value in values.items():
        write(service, Char.SETTINGS, {"category_sensitivity": {category: value}})
    write(service, Char.SETTINGS, {"sensitivity": "high"})
    for invalid in ({"phone": "max"}, {"other": "high"}, [], None):
        write(service, Char.SETTINGS, {"category_sensitivity": invalid})
    assert service.stats.bad_writes == 4
    saved = SettingsStore(service.settings.path).read()
    assert json.loads(service.read(Char.SETTINGS)) == saved
    assert saved["category_sensitivity"] == values and saved["sensitivity"] == "high"


def test_production_guards_and_health_budget(monkeypatch, service):
    for flag in ("--ble-open", "--simulator"):
        with pytest.raises(ValueError):
            RuntimeConfig.from_args(["--production", flag])
    monkeypatch.setenv("RTDMS_BLE_OPEN", "1")
    with pytest.raises(ValueError):
        RuntimeConfig.from_args(["--production"])
    cfg = RuntimeConfig.from_args([])
    probe = HealthProbe(
        config=cfg,
        physio_source=service.garmin,
        extra_diag=lambda: {"watch_alert_rtt_p95_ms": 102.3},
    )
    health = probe()
    assert health["ble_open"] and health["software_version"]
    assert set(health["capabilities"]) == {
        "pairing_v2", "range_clips", "category_sensitivity", "paused",
    }
    assert validate("health", health) == health and len(to_json_bytes(health)) <= 512


def test_interrupted_button_reset_retries_closed(tmp_path, owner):
    def failed_cleanup(button):
        raise OSError

    unit = Ownership(tmp_path, retire=failed_cleanup)
    with pytest.raises(OSError):
        unit.clear(button=True)
    assert not unit.open_window() and not unit.verify(TOKEN)
    retired = []
    restarted = Ownership(tmp_path, retire=retired.append)
    assert retired == [True]
    assert not restarted.public()["window_open"] and not restarted.verify(TOKEN)


@pytest.mark.parametrize("name", ["owner.sha256", "setup_code"])
def test_corrupt_pairing_state_locks_pairing_but_runtime_starts(tmp_path, clock, name):
    """FR-ALT-4: bad pairing files must not take the buzzer down with them."""
    state = tmp_path / "broken"
    state.mkdir()
    (state / name).write_text("garbage")
    unit = Ownership(state, clock)
    unit.open_window()
    assert unit.claim("A" * 16, TOKEN) is not None
    assert not unit.verify(TOKEN)


@pytest.mark.asyncio
async def test_auth_write_during_pending_claim_keeps_its_outcome(
    tmp_path, service, clock, monkeypatch
):
    from rtdms_pi import ownership

    unit = Ownership(tmp_path / "pending", clock)
    service.auth = AuthGate(unit, clock=clock)
    release = threading.Event()
    original = ownership.atomic_private

    def slow_write(*args):
        assert release.wait(3)
        original(*args)

    monkeypatch.setattr(ownership, "atomic_private", slow_write)
    unit.open_window()
    assert claim(service, provision(unit.state))["pending"]
    with pytest.raises(GattWriteRejected):
        write(service, Char.AUTH, {"token": "B" * 32})
    release.set()
    await asyncio.wait_for(service.auth._pending, 1)
    assert json.loads(service.read(Char.AUTH))["ok"]
