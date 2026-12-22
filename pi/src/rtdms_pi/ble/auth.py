"""Session gate for bless's shared service. Disk mutations run off its event loop."""

from __future__ import annotations

import asyncio
import time
from collections.abc import Callable
from typing import Any

from ..ownership import Ownership
from .contract import validate


class AuthGate:
    def __init__(
        self,
        owner: Ownership,
        ttl_s: float = 300.0,
        clock: Callable[[], float] = time.monotonic,
        open_mode: bool = False,
    ) -> None:
        self.open_mode = open_mode
        self.owner = owner
        self.ttl_s = float(ttl_s)
        self._clock = clock
        self._last_auth_time: float | None = None
        self._generation = -1
        self.result: dict[str, Any] = {"seq": 0, "ok": False}
        self._pending: asyncio.Task[None] | None = None

    @property
    def authed(self) -> bool:
        if self.open_mode:
            return True
        return (
            self._last_auth_time is not None
            and self._generation == self.owner.generation
            and self._clock() - self._last_auth_time < self.ttl_s
        )

    def touch(self) -> None:
        if self.authed:
            self._last_auth_time = self._clock()

    def reset(self) -> None:
        self._last_auth_time = None
        self.result = {"seq": self.result["seq"] + 1, "ok": False}

    def reject(self, reason: str = "bad_request") -> bool:
        self.reset()
        self.result["reason"] = reason
        return False

    def accept(self, payload: dict[str, Any]) -> bool:
        if self._pending:
            return False  # keep the pending outcome readable
        clean = validate("auth", payload)
        if clean is None or clean != payload:
            return self.reject()
        if clean.get("claim"):
            self._mutate(
                lambda: self.owner.claim(clean["token"], clean["owner_secret"]), login=True
            )
            return True  # read auth for final outcome
        self.reset()
        self._generation = self.owner.generation
        if not self.owner.verify(clean["token"]):
            self.result["reason"] = "wrong_code"
            return False
        self._last_auth_time = self._clock()
        self.result["ok"] = True
        return True

    def forget(self) -> None:
        if self.open_mode or not self.authed or self._pending:
            self.reject()
            return
        generation = self._generation

        def clear() -> str | None:
            if not self.owner.clear(button=False, generation=generation):
                return "bad_request"
            return None

        self._mutate(clear, login=False)

    def _mutate(self, operation: Callable[[], str | None], *, login: bool) -> None:
        self.reset()
        result = self.result
        result["pending"] = True
        generation = self.owner.generation

        def work() -> str | None:
            try:
                return operation()
            except OSError:
                return "bad_request"

        def finish(reason: str | None) -> None:
            result.pop("pending")
            if reason is not None:
                result["reason"] = reason
            elif self.result is result and self.owner.generation == generation + 1:
                result["ok"] = True
                if login:
                    self._generation = generation + 1
                    self._last_auth_time = self._clock()
            else:
                result["reason"] = "bad_request"

        async def run() -> None:
            try:
                finish(await asyncio.to_thread(work))
            finally:
                self._pending = None

        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:  # synchronous in-process GATT
            finish(work())
        else:
            self._pending = loop.create_task(run())
