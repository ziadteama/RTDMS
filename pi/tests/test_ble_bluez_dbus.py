"""Exercise Bless's real exported methods on a private Unix D-Bus."""

from __future__ import annotations

import asyncio
import shutil
from types import SimpleNamespace

import pytest
from test_ble_service import fixture

from rtdms_pi.ble.bless_gatt import BlessGatt
from rtdms_pi.ble.uuids import Char
from rtdms_pi.payloads import to_json_bytes


@pytest.mark.asyncio
async def test_bless_characteristic_dispatch_uses_each_bluez_device(service):
    daemon = shutil.which("dbus-daemon")
    if daemon is None:
        pytest.skip("dbus-daemon unavailable")
    dbus = pytest.importorskip("dbus_next")
    aio = pytest.importorskip("dbus_next.aio")
    backend = pytest.importorskip("bless.backends.bluezdbus.dbus.characteristic")
    process = await asyncio.create_subprocess_exec(
        daemon, "--session", "--nofork", "--print-address=1", stdout=asyncio.subprocess.PIPE,
    )
    port = BlessGatt()
    bluez_bus = gatt_bus = None
    try:
        assert process.stdout is not None
        address = (await asyncio.wait_for(process.stdout.readline(), 5)).decode().strip()
        assert address.startswith("unix:")
        gatt_bus = await aio.MessageBus(bus_address=address).connect()
        bluez_bus = await aio.MessageBus(bus_address=address).connect()
        await bluez_bus.request_name("org.bluez")
        owner, other = "/org/bluez/hci0/dev_01", "/org/bluez/hci0/dev_02"

        def managed_objects(message):
            if (
                message.message_type == dbus.MessageType.METHOD_CALL
                and message.interface == "org.freedesktop.DBus.ObjectManager"
                and message.member == "GetManagedObjects"
            ):
                return dbus.Message.new_method_return(message, "a{oa{sa{sv}}}", [{
                    peer: {"org.bluez.Device1": {"Connected": dbus.Variant("b", True)}}
                    for peer in (owner, other)
                }])
            return None

        bluez_bus.add_message_handler(managed_objects)
        port.set_disconnect_handler(service.on_disconnect)
        app = SimpleNamespace(
            Read=lambda char: bytes(port._read(SimpleNamespace(uuid=char.UUID))),
            Write=lambda char, data: port._write(SimpleNamespace(uuid=char.UUID), data),
        )
        exported = {}
        for char in (Char.AUTH, Char.SETTINGS):
            handlers = service.port.characteristics[char.uuid]
            port.add_characteristic(char.uuid, handlers.props, handlers.on_read, handlers.on_write)
            characteristic = backend.BlueZGattCharacteristic(
                char.uuid, [backend.Flags.READ, backend.Flags.WRITE], int(char),
                SimpleNamespace(path="/service", app=app),
            )
            gatt_bus.export(characteristic.path, characteristic)
            port._paths[characteristic.path] = char.uuid
            exported[char] = characteristic.path
        await port._start_monitor(gatt_bus)

        async def call(char, peer, payload=None):
            options = {"device": dbus.Variant("o", peer)} if peer is not None else {}
            reading = payload is None
            message = dbus.Message(
                destination=gatt_bus.unique_name, path=exported[char],
                interface="org.bluez.GattCharacteristic1",
                member="ReadValue" if reading else "WriteValue",
                signature="a{sv}" if reading else "aya{sv}",
                body=[options] if reading else [to_json_bytes(payload), options],
            )
            return await asyncio.wait_for(bluez_bus.call(message), 5)

        assert (await call(Char.AUTH, owner, fixture("auth"))).message_type == (
            dbus.MessageType.METHOD_RETURN
        )
        assert (await call(Char.SETTINGS, owner)).body[0]
        assert not (await call(Char.SETTINGS, other)).body[0]
        assert not (await call(Char.SETTINGS, None)).body[0]
        rejected = await call(Char.SETTINGS, other, {"sensitivity": "high"})
        assert rejected.error_name == "org.bluez.Error.NotAuthorized"
        assert (await call(Char.SETTINGS, owner, {"sensitivity": "low"})).message_type == (
            dbus.MessageType.METHOD_RETURN
        )
        assert service.settings.read()["sensitivity"] == "low"
    finally:
        try:
            await port.stop()
        finally:
            for bus in (gatt_bus, bluez_bus):
                if bus is not None and bus.connected:
                    bus.disconnect()
            if process.returncode is None:
                process.terminate()
            await process.wait()
