"""FR-UNT-1/6, THR-1/3. One ownership state shared by BLE and every HTTP port."""

from __future__ import annotations

import hashlib
import hmac
import logging
import math
import os
import re
import threading
import time
from collections.abc import Callable
from pathlib import Path
from typing import Any

from .pairing import atomic_private, normalize, provision, sync_directory


class Ownership:
    def __init__(
        self,
        state: Path,
        clock: Callable[[], float] = time.monotonic,
        retire: Callable[[bool], None] | None = None,
    ) -> None:
        self.state = state
        self._clock = clock
        self._retire = retire
        self._lock = threading.Lock()
        self._deadline = 0.0
        self._wrong = 0
        self._path = state / "owner.sha256"
        self._reset = state / ".reset"
        self._resetting = False
        self._digest: bytes | None = None
        self.generation = 0
        # FR-ALT-4: bad or unwritable pairing state locks pairing; it never stops the runtime,
        # because the buzzer must keep working.
        try:
            self._code = provision(
                state, Path(os.environ["RTDMS_PSK_FILE"]) if os.getenv("RTDMS_PSK_FILE") else None
            )
        except (OSError, ValueError):
            self._code = ""  # matches no claim
            logging.getLogger(__name__).error("Setup code unusable; claiming is disabled")
        try:
            self._load()
        except (OSError, ValueError):
            self._resetting = True  # no new owner until a button reset or a clean restart
            logging.getLogger(__name__).error("Ownership state unusable; pairing is locked")

    def _load(self) -> None:
        if self._reset.exists():
            self._resetting = True
            self._finish_reset(button=self._reset.read_bytes().strip() == b"button")
        elif self._path.exists():
            self._path.chmod(0o600)
            digest = self._path.read_bytes().strip()
            if not re.fullmatch(rb"[0-9a-f]{64}", digest):
                raise ValueError("invalid ownership file")
            self._digest = bytes.fromhex(digest.decode())
        elif self._retire:
            # Never hand legacy incidents to the first phone after migration.
            self._retire(False)

    def verify(self, secret: str) -> bool:
        digest = self._digest
        return (
            digest is not None
            and secret.isascii()
            and hmac.compare_digest(hashlib.sha256(secret.encode()).digest(), digest)
        )

    def bearer(self, header: str) -> bool:
        scheme, _, value = header.partition(" ")
        return scheme.lower() == "bearer" and self.verify(value)

    def public(self) -> dict[str, Any]:
        left = max(0, math.ceil(self._deadline - self._clock()))
        return {
            "contract": 1,
            "state": "owned" if self._digest else "unowned",
            "window_open": bool(left),
            "seconds_left": left,
        }

    def open_window(self) -> bool:
        with self._lock:
            if self._digest is not None or self._resetting:
                return False
            if self._clock() >= self._deadline:
                self._wrong = 0
                self._deadline = self._clock() + 60
            return True

    def claim(self, code: str, secret: str) -> str | None:
        if not re.fullmatch(r"[A-Za-z0-9_-]{32,64}", secret):
            return "bad_request"
        try:
            normalized = normalize(code)
        except ValueError:
            return "bad_request"
        with self._lock:
            if self._digest is not None:
                return "owned"
            if self._wrong >= 5:
                return "rate_limited"
            if self._clock() >= self._deadline:
                return "window_closed"
            if not hmac.compare_digest(normalized, self._code):
                self._wrong += 1
                if self._wrong == 5:
                    self._deadline = 0
                    return "rate_limited"
                return "wrong_code"
            digest = hashlib.sha256(secret.encode()).digest()
            atomic_private(self._path, digest.hex())
            self._deadline = 0
            self.generation += 1
            self._digest = digest
            return None

    def _finish_reset(self, *, button: bool) -> None:
        self._path.unlink(missing_ok=True)
        if self._retire:
            self._retire(button)
        sync_directory(self.state)
        self._reset.unlink(missing_ok=True)
        sync_directory(self.state)
        self._resetting = False

    def clear(self, *, button: bool, generation: int | None = None) -> bool:
        with self._lock:
            if not button and (self._digest is None or generation != self.generation):
                return False
            self._deadline = 0
            self._wrong = 0
            self._digest = None
            self.generation += 1
            # If interrupted, finish the reset on boot without reopening a window.
            self._resetting = True
            atomic_private(self._reset, "button" if button else "forget")
            self._finish_reset(button=button)
            if button:
                self._deadline = self._clock() + 60
            return True
