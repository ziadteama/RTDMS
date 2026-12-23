from __future__ import annotations

import asyncio
import sys
from enum import Flag, auto
from types import SimpleNamespace

import pytest
import pytest_asyncio
from dms_physiology.garmin_rr import RrPacket, encode
from test_ble_service import fixture

from rtdms_pi import pairing
from rtdms_pi.ble.bless_gatt import BlessGatt, connected_flag
from rtdms_pi.ble.gatt import GattWriteRejected
from rtdms_pi.ble.server import run_ble
from rtdms_pi.ble.uuids import GARMIN_CHAR_UUID, SERVICE_UUID, Char
from rtdms_pi.config import RuntimeConfig
from rtdms_pi.payloads import to_json_bytes
from rtdms_pi.runtime import Runtime
from rtdms_pi.sources import ScriptedFrameSource


class Props(Flag):  # real bless enums are Flag: `0 | Props.x` raises TypeError
    read = auto()
    write = auto()
    write_without_response = auto()
    notify = auto()


class Perms(Flag):
    readable = auto()
    writeable = auto()


class DBusError(Exception):
    def __init__(self, name, text):
        super().__init__(text)
        self.type = name


OWNER = "/org/bluez/hci0/dev_01"
WATCH = "/org/bluez/hci0/dev_02"
OTHER = "/org/bluez/hci0/dev_03"


class Bus:
    def __init__(self):
        self.handlers = []
        self.calls = []
        self.disconnects = 0
        self.connected = True
        self.gone = asyncio.Event()
        self.devices = {OWNER: {
            "org.bluez.Device1": {"Connected": SimpleNamespace(value=True)}
        }}

    def add_message_handler(self, handler):
        self.handlers.append(handler)

    def remove_message_handler(self, handler):
        self.handlers.remove(handler)

    async def call(self, message):
        self.calls.append(message)
        body = {"GetManagedObjects": [self.devices], "GetNameOwner": [":1.1"]}
        return SimpleNamespace(message_type="return", body=body.get(message.member, []))

    async def wait_for_disconnect(self):
        await self.gone.wait()

    def disconnect(self):
        self.disconnects += 1
        self.connected = False
        self.gone.set()

    def fire(self, body, **kwargs):
        fields = dict(
            message_type="signal",
            sender=":1.1",
            interface="org.freedesktop.DBus.Properties",
            member="PropertiesChanged",
            path=OWNER,
            body=body,
        )
        fields.update(kwargs)
        for handler in self.handlers:
            handler(SimpleNamespace(**fields))

    def peer(self, path, connected):
        self.fire(["org.bluez.Device1", {"Connected": SimpleNamespace(value=connected)}, []],
                  path=path)

@pytest.fixture
def dbus(monkeypatch):
    module = SimpleNamespace(
        DBusError=DBusError,
        Message=SimpleNamespace,
        MessageType=SimpleNamespace(SIGNAL="signal", METHOD_CALL="call", METHOD_RETURN="return"),
    )
    monkeypatch.setitem(sys.modules, "dbus_next", module)
    monkeypatch.setitem(sys.modules, "dbus_next.errors", SimpleNamespace(DBusError=DBusError))
    return module


@pytest.fixture
def bless(monkeypatch):
    monkeypatch.setitem(
        sys.modules,
        "bless",
        SimpleNamespace(
            BlessServer=Server,
            GATTCharacteristicProperties=Props,
            GATTAttributePermissions=Perms,
        ),
    )


class Server:
    def __init__(self, **kwargs):
        self.bus = Bus()
        self.services = []
        self.chars = {}
        self.updates = []
        self.stops = 0
        self.started = False

    async def add_new_service(self, uuid):
        self.services.append(uuid)

    async def add_new_characteristic(self, service, uuid, props, value, permissions):
        assert service == SERVICE_UUID
        self.chars[uuid] = SimpleNamespace(
            uuid=uuid, value=value, props=props, permissions=permissions,
            gatt=SimpleNamespace(
                path=f"/service/char{len(self.chars)}",
                emit_properties_changed=lambda changes: self.updates.append((uuid, changes)),
            ),
        )

    async def start(self):
        self.started = True

    async def stop(self):
        self.stops += 1

    def get_characteristic(self, uuid):
        return self.chars[uuid]

    def update_value(self, service, uuid):
        self.updates.append((service, uuid))


    def request(self, uuid, method, peer, raw=None, sender=":1.1"):
        characteristic = self.chars[uuid]
        options = {} if peer is None else {"device": SimpleNamespace(signature="o", value=peer)}
        self.bus.fire(
            [options] if method == "ReadValue" else [raw, options],
            message_type="call", sender=sender, interface="org.bluez.GattCharacteristic1",
            member=method, path=characteristic.gatt.path,
            signature="a{sv}" if method == "ReadValue" else "aya{sv}",
        )

    def read(self, char, peer, **kwargs):
        self.request(char.uuid, "ReadValue", peer, **kwargs)
        return self.read_request_func(self.chars[char.uuid])

    def write(self, char, peer, payload):
        uuid = char.uuid if isinstance(char, Char) else char
        raw = payload if isinstance(payload, bytes) else to_json_bytes(payload)
        self.request(uuid, "WriteValue", peer, raw)
        self.write_request_func(self.chars[uuid], raw)


@pytest_asyncio.fixture
async def adapter(service, bless, dbus):
    port = BlessGatt()
    for uuid, char in service.port.characteristics.items():
        port.add_characteristic(uuid, char.props, char.on_read, char.on_write)
    port.set_disconnect_handler(service.on_disconnect)
    service.port = port
    await port.start("test")
    try:
        yield port, port.server
    finally:
        await port.stop()


@pytest.mark.asyncio
async def test_one_service_and_dispatch(monkeypatch, service, adapter) -> None:
    port, server = adapter
    assert server.services == [SERVICE_UUID]
    assert len(server.chars) == 13
    assert server.chars[GARMIN_CHAR_UUID].props == Props.write | Props.write_without_response
    assert server.chars[Char.SETTINGS.uuid].props == Props.read | Props.write
    assert server.chars[Char.RESULT.uuid].props == Props.notify
    assert not server.read(Char.HEALTH, OWNER)
    monkeypatch.setitem(sys.modules, "dbus_next.errors", None)
    with pytest.raises(GattWriteRejected):
        server.write(Char.CLOCK, OWNER, {"phone_ms": 1})
    server.write(Char.AUTH, OWNER, fixture("auth"))
    port.notify(Char.ALERT.uuid, b"value")
    assert server.updates == [(Char.ALERT.uuid, {"Value": b"value"})]
    assert server.chars[Char.ALERT.uuid].value is None
    assert service.auth.authed
    port.on_disconnect()
    assert not service.auth.authed and server.started and server.stops == 0
    await port.stop()
    assert server.stops == 1


@pytest.mark.asyncio
async def test_server_lifecycle(tmp_path, service) -> None:
    runtime = Runtime(ScriptedFrameSource([]), service.garmin, service.player, service.state)
    config = RuntimeConfig(state_dir=tmp_path, ble_name="Custom-Pi")
    stop = asyncio.Event()
    task = asyncio.create_task(run_ble(config, runtime, stop, port=service.port))
    await asyncio.sleep(0)
    assert service.port.advertising and service.port.name == "Custom-Pi"
    stop.set()
    await task
    assert not service.port.advertising
    assert len((tmp_path / "setup_code").read_text().strip()) >= 16
    assert (tmp_path / "setup_code").stat().st_mode & 0o777 == 0o600


def test_cli_switches() -> None:
    assert RuntimeConfig.from_args(["--ble"]).ble is True
    assert RuntimeConfig.from_args(["--no-ble"]).ble is False
    assert RuntimeConfig.from_args(["--fake-ble"]).fake_ble


def test_write_not_authorized(service, dbus, caplog) -> None:
    port = BlessGatt()
    char = service.port.characteristics[Char.CLOCK.uuid]
    port.add_characteristic(Char.CLOCK.uuid, char.props, char.on_read, char.on_write)
    payload = b'{"phone_ms":1,"token":"private-test-token"}'
    with pytest.raises(DBusError) as caught:
        port._write(SimpleNamespace(uuid=Char.CLOCK.uuid), payload)
    assert caught.value.type == "org.bluez.Error.NotAuthorized"
    assert str(caught.value) == "authentication required"
    assert "BLE write rejected: authentication required" in caplog.text
    assert "private-test-token" not in caplog.text
    assert "phone_ms" not in caplog.text


@pytest.mark.parametrize(
    ("body", "expected"),
    [
        (["org.bluez.Device1", {"Connected": SimpleNamespace(value=False)}, []], False),
        (["org.bluez.Device1", {"Connected": SimpleNamespace(value=True)}, []], True),
        (["org.bluez.Adapter1", {"Connected": SimpleNamespace(value=False)}, []], None),
        (["org.bluez.Device1", {"Paired": SimpleNamespace(value=False)}, []], None),
        (["org.bluez.Device1", {}, ["Connected"]], None),
        (["org.bluez.Device1", {"Connected": SimpleNamespace(value=0)}, []], None),
        ([], None),
        (None, None),
    ],
)
def test_connected_flag(body, expected) -> None:
    assert connected_flag(body) is expected


@pytest.mark.asyncio
async def test_owner_disconnect_and_unrelated_bluez_signals(adapter, service):
    port, server = adapter
    bus = server.bus
    assert bus.connected and len(bus.handlers) == 1
    assert bus.calls[0].member == "AddMatch"
    assert bus.calls[0].body == ["type='signal',sender='org.bluez'"]
    server.write(Char.AUTH, OWNER, fixture("auth"))
    assert service.auth.authed
    for interface, changed in [
        ("org.bluez.Adapter1", {"Connected": SimpleNamespace(value=False)}),
        ("org.bluez.Device1", {"Paired": SimpleNamespace(value=False)}),
    ]:
        bus.fire([interface, changed, []])
    body = ["org.bluez.Device1", {"Connected": SimpleNamespace(value=False)}, []]
    for overrides in [
        {"message_type": "return"},
        {"interface": "other"},
        {"member": "other"},
        {"path": "/other/device"},
        {"sender": ":1.9"},
    ]:
        bus.fire(body, **overrides)
    bus.peer(WATCH, True)
    bus.peer(WATCH, False)
    assert service.auth.authed and server.read(Char.SETTINGS, OWNER)
    bus.peer(OWNER, False)
    bus.peer(OWNER, True)
    assert not service.auth.authed and not server.read(Char.SETTINGS, OWNER)
    with pytest.raises(DBusError):
        server.write(Char.COMMAND, OWNER, {"cmd": "forget_owner"})
    assert server.started and server.stops == 0
    await port.stop()
    await port.stop()
    assert bus.disconnects == 1 and server.stops == 1


def test_pairing_and_advertising_names(tmp_path, monkeypatch, capsys) -> None:
    monkeypatch.delenv("RTDMS_BLE_NAME", raising=False)
    monkeypatch.setattr(pairing, "render_qr_ascii", lambda text: "")
    assert RuntimeConfig().ble_name == "RTDMS-Pi"
    assert RuntimeConfig.from_args([]).ble_name == "RTDMS-Pi"
    assert RuntimeConfig.from_args(["--ble-name", "X"]).ble_name == "X"
    assert (
        pairing.main(
            [
                "--state-dir",
                str(tmp_path),
                "--psk-file",
                str(tmp_path / "wifi_psk"),
                "--force",
            ]
        )
        == 0
    )
    assert ";B:RTDMS-Pi;" in capsys.readouterr().out


@pytest.mark.asyncio
@pytest.mark.parametrize("first", [OWNER, OTHER])
async def test_owner_io_and_takeover_with_two_phones(adapter, first, service):
    port, server = adapter
    server.bus.peer(OWNER, False)
    server.bus.peer(first, True)
    second = OTHER if first == OWNER else OWNER
    server.bus.peer(second, True)
    server.write(Char.AUTH, OWNER, fixture("auth"))
    server.write(Char.SETTINGS, OWNER, {"sensitivity": "low"})
    assert service.settings.read()["sensitivity"] == "low"
    assert server.read(Char.SETTINGS, OWNER)
    assert not server.read(Char.SETTINGS, OTHER)
    with pytest.raises(DBusError):
        server.write(Char.COMMAND, OTHER, {"cmd": "forget_owner"})
    for invalid in ({"token": "X" * 32}, b"{", fixture("auth_claim")):
        with pytest.raises(DBusError):
            server.write(Char.AUTH, OTHER, invalid)
        assert server.read(Char.SETTINGS, OWNER)
    port.notify(Char.ALERT.uuid, b"private")
    assert not server.updates
    server.write(Char.AUTH, OTHER, fixture("auth"))
    assert not server.read(Char.SETTINGS, OWNER)
    assert server.read(Char.SETTINGS, OTHER)
    with pytest.raises(DBusError):
        server.write(Char.SETTINGS, OWNER, {"sensitivity": "low"})
    server.bus.peer(OWNER, False)
    assert server.read(Char.SETTINGS, OTHER)
    port.notify(Char.ALERT.uuid, b"new owner")
    assert server.updates == [(Char.ALERT.uuid, {"Value": b"new owner"})]


@pytest.mark.asyncio
@pytest.mark.parametrize("watch_first", [False, True])
async def test_watch_traffic_and_owner_notifications_in_both_orders(adapter, service, watch_first):
    port, server = adapter
    packet = encode(RrPacket(1, 1000, 70, (800,)))
    if watch_first:
        server.bus.peer(OWNER, False)
        server.bus.peer(WATCH, True)
        server.write(GARMIN_CHAR_UUID, WATCH, packet)
        server.bus.peer(OWNER, True)
    server.write(Char.AUTH, OWNER, fixture("auth"))
    if not watch_first:
        server.bus.peer(WATCH, True)
        port.notify(Char.ALERT.uuid, b"unknown watch")
        assert not server.updates
        server.write(GARMIN_CHAR_UUID, WATCH, b"")
        port.notify(Char.ALERT.uuid, b"invalid RR")
        assert not server.updates
        server.write(GARMIN_CHAR_UUID, WATCH, packet)
    assert service.garmin.tracker.received == 1
    assert server.read(Char.SETTINGS, OWNER)
    assert not server.read(Char.SETTINGS, WATCH)
    port.notify(Char.ALERT.uuid, b"normal setup")
    assert server.updates == [(Char.ALERT.uuid, {"Value": b"normal setup"})]

    server.bus.peer(OTHER, True)
    server.write(Char.INCIDENT, OWNER, {"t_crash": 123, "g_peak": 4.5})
    assert len(server.updates) == 1
    assert server.read(Char.ALERT, OWNER) and not server.read(Char.ALERT, OTHER)
    server.write(Char.SETTINGS, OWNER, {"sensitivity": "low"})
    assert service.settings.read()["sensitivity"] == "low"
    server.write(GARMIN_CHAR_UUID, WATCH, encode(RrPacket(2, 2000, 70, (800,))))
    assert service.garmin.tracker.received == 2
    port.notify(Char.WATCH_ALERT.uuid, bytes([0, 1]))
    assert server.updates[-1] == (SERVICE_UUID, Char.WATCH_ALERT.uuid)
    assert server.read(Char.WATCH_ALERT, WATCH)

    server.bus.peer(OTHER, False)
    server.bus.peer(WATCH, False)
    assert server.read(Char.SETTINGS, OWNER)
    port.notify(Char.ALERT.uuid, b"watch gone")
    assert server.updates[-1] == (Char.ALERT.uuid, {"Value": b"watch gone"})
    server.write(Char.INCIDENT, OWNER, {"t_crash": 124, "g_peak": 4.5})
    assert server.updates[-1][0] == Char.RESULT.uuid
    server.bus.peer(WATCH, True)
    port.notify(Char.ALERT.uuid, b"needs fresh RR")
    assert server.updates[-1][0] == Char.RESULT.uuid


@pytest.mark.asyncio
async def test_open_mode_serves_a_phone_that_never_writes_auth(service, bless, dbus):
    """The app sends no auth write without a token; its first write is the clock."""
    service.auth.open_mode = True
    port = BlessGatt(open_mode=True)
    for uuid, char in service.port.characteristics.items():
        port.add_characteristic(uuid, char.props, char.on_read, char.on_write)
    port.set_disconnect_handler(service.on_disconnect)
    await port.start("test")
    server = port.server
    try:
        server.write(Char.CLOCK, OWNER, fixture("clock"))
        server.write(Char.SETTINGS, OWNER, {"sensitivity": "low"})
        assert service.settings.read()["sensitivity"] == "low"
        assert server.read(Char.SETTINGS, OWNER)
        port.notify(Char.ALERT.uuid, b"open")
        assert server.updates == [(Char.ALERT.uuid, {"Value": b"open"})]
    finally:
        await port.stop()


@pytest.mark.asyncio
@pytest.mark.parametrize("is_open", [False, True])
async def test_run_ble_tells_the_adapter_about_open_mode(tmp_path, service, monkeypatch, is_open):
    seen = []

    def adapter_factory(*, open_mode):
        seen.append(open_mode)
        return service.port

    monkeypatch.setattr("rtdms_pi.ble.server.BlessGatt", adapter_factory)
    runtime = Runtime(ScriptedFrameSource([]), service.garmin, service.player, service.state)
    stop = asyncio.Event()
    stop.set()
    await run_ble(RuntimeConfig(state_dir=tmp_path, ble_open=is_open), runtime, stop)
    assert seen == [is_open]


@pytest.mark.asyncio
async def test_identity_is_trusted_single_use_and_expires(adapter):
    _, server = adapter
    server.write(Char.AUTH, OWNER, fixture("auth"))
    assert server.read(Char.SETTINGS, OWNER)
    assert not server.read(Char.SETTINGS, OWNER, sender=":1.9")
    assert not server.read(Char.SETTINGS, None)
    with pytest.raises(DBusError):
        server.write(Char.COMMAND, None, {"cmd": "forget_owner"})
    path = server.chars[Char.SETTINGS.uuid]
    assert not server.read_request_func(path)  # preceding valid request was consumed
    server.request(Char.SETTINGS.uuid, "ReadValue", OWNER)
    await asyncio.sleep(0)
    assert not server.read_request_func(path)  # dispatch never happened in that turn
    server.request(Char.ALERT.uuid, "ReadValue", OWNER)
    assert not server.read_request_func(path)  # bound to the wrong characteristic


@pytest.mark.asyncio
@pytest.mark.parametrize("loss", ["invalidated", "bluez-restart"])
async def test_monitor_loss_fails_closed_without_blocking_watch(adapter, service, loss):
    port, server = adapter
    server.write(Char.AUTH, OWNER, fixture("auth"))
    server.bus.peer(WATCH, True)
    if loss == "invalidated":
        server.bus.fire(["org.bluez.Device1", {}, ["Connected"]], path=WATCH)
    else:
        server.bus.fire(
            ["org.bluez", ":1.1", ""], sender="org.freedesktop.DBus",
            interface="org.freedesktop.DBus", member="NameOwnerChanged",
        )
    assert not service.auth.authed and not server.read(Char.HEALTH, OWNER)
    with pytest.raises(DBusError):
        server.write(Char.AUTH, OWNER, fixture("auth"))
    port.notify(Char.ALERT.uuid, b"blocked")
    assert not server.updates
    server.write(GARMIN_CHAR_UUID, WATCH, encode(RrPacket(1, 1000, 70, (800,))))
    assert service.garmin.tracker.received == 1
    port.notify(Char.WATCH_ALERT.uuid, bytes([0, 1]))
    assert server.updates[-1] == (SERVICE_UUID, Char.WATCH_ALERT.uuid)
