"""Clock alignment effects."""

from typing import Any

from ..state import RuntimeState


def handle_clock(payload: dict[str, Any], state: RuntimeState, pi_time_ms: int) -> None:
    state.phone_clock.on_clock_write(pi_time_ms, payload["phone_ms"])
