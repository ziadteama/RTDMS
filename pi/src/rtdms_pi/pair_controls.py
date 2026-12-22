"""Local-only pairing controls. No GPIO imports on a development machine."""

import importlib
import json
import logging
import socket
import threading
from collections.abc import Callable
from typing import Any

from .ownership import Ownership


class PairControls:
    def __init__(
        self, owner: Ownership, pin: int | None, health: Callable[[], dict[str, Any]] | None = None
    ) -> None:
        self.owner = owner
        self.health = health
        self.button: Any = None
        self.path = owner.state / "pair.sock"
        self.sock = socket.socket(socket.AF_UNIX)
        self.thread = threading.Thread(target=self._serve, daemon=True, name="pair-control")
        try:
            self.path.unlink(missing_ok=True)
            self.sock.bind(str(self.path))
            self.path.chmod(0o600)
            self.sock.listen(2)
            self.thread.start()
        except OSError:  # the button and the buzzer still work without the CLI
            logging.getLogger(__name__).error("Pairing control socket unavailable")
        if pin is not None:
            try:
                self.button = importlib.import_module("gpiozero").Button(
                    pin, pull_up=True, bounce_time=0.08, hold_time=10, hold_repeat=False
                )
                self.button.when_pressed = owner.open_window
                self.button.when_held = self._reset
            except Exception:
                logging.getLogger(__name__).error("Pairing GPIO unavailable")

    def _reset(self) -> None:
        try:
            self.owner.clear(button=True)
        except OSError:
            logging.getLogger(__name__).error("Ownership reset failed")

    def _serve(self) -> None:
        while True:
            try:
                conn, _ = self.sock.accept()
            except OSError:
                return
            with conn:
                try:
                    conn.settimeout(2)
                    command = conn.recv(4, socket.MSG_WAITALL)
                    if command == b"stat" and self.health:
                        status = self.health()
                        status.pop("physio_diag", None)
                        conn.sendall(json.dumps(status).encode())
                    elif command == b"open" and self.owner.open_window():
                        conn.sendall(b"ok")
                except Exception:  # a bad health probe must not end the CLI socket
                    logging.getLogger(__name__).error("Pairing control request failed")

    def close(self) -> None:
        if self.button is not None:
            self.button.close()
        if self.thread.is_alive():
            self.sock.shutdown(socket.SHUT_RDWR)
            self.thread.join(timeout=3)
        self.sock.close()
        self.path.unlink(missing_ok=True)
