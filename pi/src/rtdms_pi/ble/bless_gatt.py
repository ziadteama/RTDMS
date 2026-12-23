"""Single-service bless adapter with peer-bound requests and guarded broadcasts."""

import asyncio
import importlib
import logging
from collections.abc import Callable
from typing import Any

from .gatt import Characteristic, GattWriteRejected
from .uuids import GARMIN_CHAR_UUID, SERVICE_UUID, Char

_GATT = "org.bluez.GattCharacteristic1"
_PUBLIC = {GARMIN_CHAR_UUID, Char.WATCH_ALERT.uuid, Char.PAIRING.uuid, Char.AUTH.uuid}


def connected_flag(message: Any) -> bool | None:
    """Parse a PropertiesChanged signal body without importing D-Bus."""
    if not isinstance(message, (list, tuple)) or len(message) != 3:
        return None
    interface, changed, _invalidated = message
    if interface != "org.bluez.Device1" or not isinstance(changed, dict):
        return None
    return _device_connected(changed)


def _device_connected(properties: dict[str, Any]) -> bool | None:
    value = getattr(properties.get("Connected"), "value", None)
    return value if isinstance(value, bool) else None


class BlessGatt:
    def __init__(self, *, open_mode: bool = False) -> None:
        self._open_mode = open_mode  # dev only: no auth write is sent, so there is no owner peer
        self.characteristics: dict[str, Characteristic] = {}
        self.server: Any = None  # untyped optional hardware boundary
        self._disconnect: Callable[[], None] = lambda: None
        self._bus: Any = None
        self._bluez: str | None = None
        self._peers: set[str] | None = None
        self._watches: set[str] = set()
        self._revision = 0
        self._owner: str | None = None
        self._request: tuple[str, str, str] | None = None
        self._paths: dict[str, str] = {}
        self._monitor: asyncio.Task[None] | None = None
        self._message_handler: Callable[[Any], None] | None = None

    def add_characteristic(
        self,
        uuid: str,
        props: frozenset[str],
        on_read: Callable[[], bytes] | None,
        on_write: Callable[[bytes, bool], bool | None] | None,
    ) -> None:
        self.characteristics[uuid.lower()] = Characteristic(props, on_read, on_write)

    def set_disconnect_handler(self, callback: Callable[[], None]) -> None:
        self._disconnect = callback

    def on_disconnect(self) -> None:
        self._owner = None
        self._disconnect()

    def _connected(self, peer: str | None) -> bool:
        return (
            self._bus is not None and bool(self._bus.connected)
            and self._peers is not None and peer in self._peers
        )

    def _forget_request(self, request: tuple[str, str, str]) -> None:
        if self._request is request:
            self._request = None

    def _take_peer(self, uuid: str, method: str) -> str | None:
        request, self._request = self._request, None
        if request is not None and request[:2] == (uuid, method):
            return request[2]
        return None

    def _read(self, characteristic: Any, **kwargs: Any) -> bytearray:
        uuid = str(characteristic.uuid).lower()
        peer = self._take_peer(uuid, "ReadValue")
        allowed = self._open_mode or (peer == self._owner and self._connected(peer))
        if uuid not in _PUBLIC and not allowed:
            return bytearray()
        callback = self.characteristics[uuid].on_read
        return bytearray(callback() if callback else b"")

    def _write(self, characteristic: Any, value: Any, **kwargs: Any) -> None:
        uuid = str(characteristic.uuid).lower()
        peer = self._take_peer(uuid, "WriteValue")
        callback = self.characteristics[uuid].on_write
        if callback:
            try:
                if uuid == GARMIN_CHAR_UUID:
                    if callback(bytes(value), False) and peer is not None and self._connected(peer):
                        self._watches.add(peer)
                    return
                allowed = self._open_mode or (
                    self._connected(peer) and (uuid == Char.AUTH.uuid or peer == self._owner)
                )
                if not allowed:
                    raise GattWriteRejected("insufficient authentication")
                callback(bytes(value), peer != self._owner)
                if uuid == Char.AUTH.uuid:
                    self._owner = peer
            except GattWriteRejected as exc:
                logging.getLogger(__name__).warning("BLE write rejected: authentication required")
                try:  # bless 0.2.x serves D-Bus through dbus_next: only its DBusError is named
                    errors = importlib.import_module("dbus_next.errors")
                except ImportError:
                    raise exc from None
                raise errors.DBusError(
                    "org.bluez.Error.NotAuthorized", "authentication required"
                ) from None

    async def start(self, name: str) -> None:
        bless = importlib.import_module("bless")
        self.server = bless.BlessServer(name=name, loop=asyncio.get_running_loop())
        self.server.read_request_func, self.server.write_request_func = self._read, self._write
        await self.server.add_new_service(SERVICE_UUID)
        props, perms = bless.GATTCharacteristicProperties, bless.GATTAttributePermissions
        for uuid, char in self.characteristics.items():
            flags, permissions = props(0), perms(0)  # real bless enums are Flag, not int
            for prop in char.props:
                flags |= getattr(
                    props, "write_without_response" if prop == "write_no_response" else prop
                )
            if "read" in char.props:
                permissions |= perms.readable
            if char.props & {"write", "write_no_response"}:
                permissions |= perms.writeable
            await self.server.add_new_characteristic(SERVICE_UUID, uuid, flags, None, permissions)
        self._paths = {
            self.server.get_characteristic(uuid).gatt.path: uuid for uuid in self.characteristics
        }
        try:
            try:
                await self._start_monitor(self.server.bus)
            except RuntimeError:
                self._monitor_lost()
                logging.getLogger(__name__).warning("BlueZ connection monitor unavailable")
            await self.server.start()
        except BaseException:
            await self.stop()
            raise

    async def _start_monitor(self, bus: Any) -> None:
        dbus = importlib.import_module("dbus_next")
        self._bus = bus
        loop = asyncio.get_running_loop()

        def on_message(message: Any) -> None:
            # dbus-next calls user handlers before dispatching the exported method.
            # Bless's ReadValue and WriteValue call back synchronously and discard options.
            self._request = None
            msg_type, interface, member = message.message_type, message.interface, message.member
            body, path = message.body, message.path
            if msg_type == dbus.MessageType.SIGNAL and (
                message.sender == "org.freedesktop.DBus"
                and interface == "org.freedesktop.DBus"
                and member == "NameOwnerChanged"
                and body[0] == "org.bluez"
            ):
                self._bluez = None
                self._monitor_lost()
            if self._bluez is None or message.sender != self._bluez:
                return
            if msg_type == dbus.MessageType.METHOD_CALL and interface == _GATT:
                uuid = self._paths.get(path)
                if uuid is not None and (member, message.signature) in (
                    ("ReadValue", "a{sv}"), ("WriteValue", "aya{sv}"),
                ):
                    device = body[-1].get("device")
                    if getattr(device, "signature", None) == "o":
                        request = (uuid, member, device.value)
                        self._request = request
                        loop.call_soon(self._forget_request, request)
            elif msg_type == dbus.MessageType.SIGNAL:
                self._connection_signal(interface, member, path, body)

        self._message_handler = on_message
        bus.add_message_handler(on_message)

        async def call(path: str, interface: str, member: str, **kwargs: Any) -> list[Any]:
            destination = kwargs.pop("destination", "org.freedesktop.DBus")
            reply = await bus.call(dbus.Message(
                destination=destination, path=path, interface=interface, member=member, **kwargs
            ))
            if reply.message_type != dbus.MessageType.METHOD_RETURN:
                raise RuntimeError("Could not monitor BlueZ connections")
            return list(reply.body)

        daemon = "org.freedesktop.DBus"
        for match in (
            "type='signal',sender='org.bluez'",
            "type='signal',sender='org.freedesktop.DBus',"
            "member='NameOwnerChanged',arg0='org.bluez'",
        ):
            await call("/org/freedesktop/DBus", daemon, "AddMatch", signature="s", body=[match])
        revision = self._revision
        owner, = await call("/org/freedesktop/DBus", daemon, "GetNameOwner",
                            signature="s", body=["org.bluez"])
        if revision != self._revision:
            raise RuntimeError("BlueZ restarted during setup")
        self._bluez = owner
        while True:
            revision = self._revision
            objects, = await call("/", "org.freedesktop.DBus.ObjectManager", "GetManagedObjects",
                                  destination=owner)
            if self._bluez != owner:
                raise RuntimeError("BlueZ restarted during setup")
            if revision == self._revision:
                peers = set()
                for path, interfaces in objects.items():
                    if "org.bluez.Device1" in interfaces:
                        connected = _device_connected(interfaces["org.bluez.Device1"])
                        if connected is None:
                            raise RuntimeError("BlueZ connection census incomplete")
                        if connected:
                            peers.add(path)
                self._peers = peers
                break
        self._monitor = asyncio.create_task(self._watch_bus(bus))

    def _connection_signal(self, interface: str, member: str, path: str, body: list[Any]) -> None:
        if (interface, member) == ("org.freedesktop.DBus.Properties", "PropertiesChanged"):
            if path.startswith("/org/bluez/") and body[0] == "org.bluez.Device1":
                connected = connected_flag(body)
                if connected is not None or "Connected" in body[1] or "Connected" in body[2]:
                    self._peer_changed(path, connected)
        elif interface == "org.freedesktop.DBus.ObjectManager":
            if member == "InterfacesRemoved" and "org.bluez.Device1" in body[1]:
                self._peer_changed(body[0], False)
            elif member == "InterfacesAdded" and "org.bluez.Device1" in body[1]:
                self._peer_changed(body[0], _device_connected(body[1]["org.bluez.Device1"]))

    def _peer_changed(self, path: str, connected: bool | None) -> None:
        if connected is None:
            self._monitor_lost()
            return
        self._revision += 1
        if self._peers is not None:
            if connected:
                self._peers.add(path)
            else:
                self._peers.discard(path)
        if not connected:
            self._watches.discard(path)
            if path == self._owner:
                self.on_disconnect()

    def _monitor_lost(self) -> None:
        self._revision += 1
        self._peers = None
        self._watches.clear()
        self.on_disconnect()

    async def _watch_bus(self, bus: Any) -> None:
        try:
            await bus.wait_for_disconnect()
        except Exception:
            logging.getLogger(__name__).warning("BlueZ connection monitor lost")
        if self._bus is bus:
            self._monitor_lost()

    def _can_notify_owner(self) -> bool:
        if not self._connected(self._owner) or self._peers is None:
            return False
        others = self._peers - {self._owner}
        return len(others) <= 1 and others <= self._watches

    def notify(self, uuid: str, value: bytes) -> None:
        if self.server is None:
            return
        if uuid in _PUBLIC:
            self.server.get_characteristic(uuid).value = bytearray(value)
            self.server.update_value(SERVICE_UUID, uuid)
        elif self._open_mode or self._can_notify_owner():
            # Same BlueZ signal as BlessServer.update_value, without caching private bytes
            # in the exported Value property, which has no per-peer read handler.
            self.server.get_characteristic(uuid).gatt.emit_properties_changed({"Value": value})

    async def stop(self) -> None:
        bus, self._bus = self._bus, None
        if bus is not None and self._message_handler is not None:
            bus.remove_message_handler(self._message_handler)
        self._message_handler = None
        self._bluez = None
        self._request = None
        self._paths.clear()
        self._monitor_lost()
        server, self.server = self.server, None
        try:
            if server is not None and bus is not None and bus.connected:
                await server.stop()
        except IndexError:  # bless pops an empty advertisement list if start() failed
            pass
        finally:
            if bus is not None and bus.connected:
                bus.disconnect()
            if self._monitor is not None:
                await self._monitor
                self._monitor = None
