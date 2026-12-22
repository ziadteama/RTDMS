"""Owner-only runtime diagnostics and optional simulator input."""

from __future__ import annotations

import json
import math
import socket
import threading
from collections.abc import Callable, Mapping
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from dms_fusion import AlertPattern

from .buzzer import PatternPlayer
from .config import RuntimeConfig
from .health import HealthProbe
from .http_auth import protected
from .ownership import Ownership
from .payloads import (
    alert_payload,
    physio_payload,
    status_payload,
    to_json_bytes,
)
from .sources import PhysioSource
from .state import RuntimeState

VEHICLE_QUALITIES = ("good", "calibrating", "insufficient", "assisted")
VEHICLE_NUMBERS = (
    "sdlp_m", "sdlp_ratio", "reversals_per_min", "reversal_ratio", "line_crossings_per_min",
    "min_tlc_s", "speed_sd_kmh",
)


def vehicle_report(body: object) -> dict[str, object]:
    """Validate a POST /vehicle body: quality from a fixed set, finite numbers or null."""
    if not isinstance(body, dict) or body.get("quality") not in VEHICLE_QUALITIES:
        raise ValueError("quality required")
    out: dict[str, object] = {"quality": body["quality"]}
    for key in VEHICLE_NUMBERS:
        v = body.get(key)
        if v is None:
            out[key] = None
        elif isinstance(v, (int, float)) and not isinstance(v, bool) and math.isfinite(v):
            out[key] = float(v)
        else:
            raise ValueError(f"{key} must be a number")
    crash = body.get("crash", False)
    if not isinstance(crash, bool):
        raise ValueError("crash must be a boolean")
    if crash:
        out["crash"] = True  # a collision: fusion raises the crash emergency
    return out


class DebugServer:
    def __init__(
        self,
        state: RuntimeState,
        player: PatternPlayer,
        config: RuntimeConfig,
        owner: Ownership,
        settings_provider: Callable[[], Mapping[str, Any]] | None = None,
        health_probe: Callable[[], dict[str, Any]] | None = None,
        physio_source: PhysioSource | None = None,
    ) -> None:
        probe = health_probe or HealthProbe(
            state=state,
            settings_provider=settings_provider,
            physio_source=physio_source,
            config=config,
            state_dir=config.state_dir,
        )

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass  # never log request bodies / biometric values

            def reply(self, code: int, payload: dict[str, object]) -> None:
                data = to_json_bytes(payload)
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:
                s = state.snapshot()
                if self.path == "/alert":
                    payload = alert_payload(s.decision, s.t, state.phone_clock)
                elif self.path == "/status":
                    settings = settings_provider() if settings_provider else None
                    payload = status_payload(s, settings)
                elif self.path == "/physio":
                    payload = physio_payload(s, state.phone_clock)
                elif self.path == "/health":
                    payload = probe()
                else:
                    self.reply(404, {"error": "not found"})
                    return
                self.reply(200, payload)

            def do_POST(self) -> None:
                if self.path == "/vehicle" and config.simulator:
                    self.post_vehicle()
                    return
                if self.path != "/test_alert":
                    self.reply(404, {"error": "not found"})
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 1024:
                        raise ValueError("invalid body length")
                    body = json.loads(self.rfile.read(size))
                    if not isinstance(body, dict) or not isinstance(body.get("pattern"), str):
                        raise ValueError("pattern required")
                    pattern = AlertPattern(body["pattern"])
                except (ValueError, UnicodeError):
                    self.reply(400, {"error": "invalid pattern or body"})
                    return
                player.test_pattern(pattern, 2.0)
                self.reply(200, {"ok": True})

            def post_vehicle(self) -> None:
                """Driving-behaviour report from the vehicle side (the CARLA simulator today).
                Only known keys of the right type are kept; fusion uses quality "good" only."""
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    if not 0 < size <= 1024:
                        raise ValueError("invalid body length")
                    body = json.loads(self.rfile.read(size))
                    report = vehicle_report(body)
                except (ValueError, UnicodeError):
                    self.reply(400, {"error": "invalid vehicle report"})
                    return
                state.update_vehicle(report)
                self.reply(200, {"ok": True})

            def setup(self) -> None:
                self.request.settimeout(2)
                super().setup()

        class Server(ThreadingHTTPServer):
            address_family = socket.AF_INET6 if ":" in config.host else socket.AF_INET
            daemon_threads = True

        self.server = Server((config.host, config.http_port), protected(Handler, owner))
        self._thread = threading.Thread(
            target=self.server.serve_forever, daemon=True, name="http-debug"
        )

    @property
    def port(self) -> int:
        return int(self.server.server_address[1])

    def start(self) -> None:
        self._thread.start()

    def stop(self) -> None:
        if self._thread.is_alive():
            self.server.shutdown()
            self._thread.join(timeout=3)
        self.server.server_close()
