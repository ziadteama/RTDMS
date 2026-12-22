"""Read the Pi: fusion decision from the runtime's `/alert`, eye state from the camera `/status`.

Read-only and fail-safe: anything that does not answer, or answers with something unexpected, is
"offline" / "unknown", never a guessed value. The car must never act on old data, so a decision
older than `stale_s` makes the bridge report offline.
"""

from __future__ import annotations

import json
import threading
import time
from collections.abc import Callable
from dataclasses import dataclass
from typing import Any
from urllib.request import Request, urlopen

ALERT_RANK = {"none": 0, "short_beep": 1, "repeated": 2, "continuous": 3, "max": 4}

Fetch = Callable[[str], Any]
Send = Callable[[str, dict[str, Any]], None]


@dataclass(frozen=True, slots=True)
class PiState:
    online: bool = False  # /alert answered within stale_s
    pattern: str = "none"
    reasons: tuple[str, ...] = ()
    emergency: bool = False
    episode: int = 0
    face: bool | None = None  # None = camera unknown / stale
    eyes_open: bool | None = None  # None = unknown (no camera, stale, or no face)
    closure_ms: float | None = None
    alert_age_s: float | None = None

    @property
    def rank(self) -> int:
        return ALERT_RANK.get(self.pattern, 0)


def _num(v: Any) -> float | None:
    return float(v) if isinstance(v, (int, float)) and not isinstance(v, bool) else None


def parse_alert(d: Any) -> tuple[str, tuple[str, ...], bool, int] | None:
    """(pattern, reasons, emergency, episode), or None when the payload is not a valid alert."""
    if not isinstance(d, dict) or d.get("pattern") not in ALERT_RANK:
        return None
    reasons = tuple(str(r) for r in d.get("reasons") or () if isinstance(r, str))
    episode = d.get("episode")
    return (
        str(d["pattern"]),
        reasons,
        d.get("emergency") == "unresponsive",
        int(episode) if isinstance(episode, int) and not isinstance(episode, bool) else 0,
    )


def parse_camera(d: Any) -> tuple[bool | None, bool | None, float | None]:
    """(face visible, eyes open, closure_ms) from the camera server's /status."""
    if not isinstance(d, dict):
        return None, None, None
    face = d.get("face")
    if not isinstance(face, bool):
        return None, None, None
    drowsy = d.get("drowsiness")
    closure = _num(drowsy.get("closure_ms")) if isinstance(drowsy, dict) else None
    if not face or closure is None:
        return face, None, closure
    return face, closure <= 0, closure  # same rule as the emergency monitor's "eyes open"


def http_fetch(url: str, timeout_s: float = 0.4) -> Any:
    with urlopen(url, timeout=timeout_s) as r:  # noqa: S310 - fixed http URLs from the CLI
        return json.load(r)


def http_post(url: str, payload: dict[str, Any], timeout_s: float = 0.4) -> None:
    req = Request(url, json.dumps(payload).encode(), {"Content-Type": "application/json"})
    with urlopen(req, timeout=timeout_s):  # noqa: S310 - fixed http URLs from the CLI
        pass


class PiBridge:
    """Polls both URLs on a thread; `state()` is cheap and safe to call every frame."""

    def __init__(
        self,
        alert_url: str,
        camera_url: str | None = None,
        *,
        period_s: float = 0.1,
        stale_s: float = 1.0,
        fetch: Fetch = http_fetch,
        clock: Callable[[], float] = time.monotonic,
        vehicle_url: str | None = None,
        send: Send = http_post,
    ) -> None:
        self.alert_url, self.camera_url = alert_url, camera_url
        self.period_s, self.stale_s = period_s, stale_s
        self.fetch, self.clock = fetch, clock
        self.vehicle_url, self.send = vehicle_url, send
        self._outbox: dict[str, Any] | None = None
        self._last_report: dict[str, Any] = {"quality": "insufficient"}
        self._crash_until = -1.0
        self.camera_info: dict[str, Any] = {}  # latest raw camera /status (display only)
        self.vehicle_sent = 0
        self.vehicle_failed = 0
        self._alert: tuple[float, tuple[str, tuple[str, ...], bool, int]] | None = None
        self._camera: tuple[float, tuple[bool | None, bool | None, float | None]] | None = None
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    def send_vehicle(self, report: dict[str, Any]) -> None:
        """Queue a driving-behaviour report for the Pi (POST /vehicle); only the newest is kept,
        and it goes out on the next poll, never blocking the drive loop."""
        if self.vehicle_url is not None:
            with self._lock:
                self._last_report = report
                crash = self.clock() < self._crash_until
                self._outbox = {**report, "crash": True} if crash else report

    def report_crash(self, hold_s: float = 5.0) -> None:
        """A hard collision: send it now, and flag every report for `hold_s` (the Pi keeps a
        report 3 s), so fusion raises the crash emergency and the phone starts its crash SOS."""
        if self.vehicle_url is not None:
            with self._lock:
                self._crash_until = self.clock() + hold_s
                self._outbox = {**self._last_report, "crash": True}

    def poll_once(self) -> None:
        with self._lock:
            outbox, self._outbox = self._outbox, None
        if outbox is not None and self.vehicle_url is not None:
            try:
                self.send(self.vehicle_url, outbox)
                self.vehicle_sent += 1
            except (OSError, ValueError):
                self.vehicle_failed += 1
        for url, parse, slot in (
            (self.alert_url, parse_alert, "_alert"),
            (self.camera_url, parse_camera, "_camera"),
        ):
            if url is None:
                continue
            try:
                raw = self.fetch(url)
                parsed = parse(raw)
            except (OSError, ValueError):
                continue
            if parsed is None or (slot == "_camera" and parsed[0] is None):
                continue
            with self._lock:
                setattr(self, slot, (self.clock(), parsed))
                if slot == "_camera":
                    self.camera_info = raw

    def state(self) -> PiState:
        now = self.clock()
        with self._lock:
            alert, camera = self._alert, self._camera
        out: dict[str, Any] = {}
        if alert is not None and now - alert[0] <= self.stale_s:
            pattern, reasons, emergency, episode = alert[1]
            out.update(
                online=True,
                pattern=pattern,
                reasons=reasons,
                emergency=emergency,
                episode=episode,
                alert_age_s=round(now - alert[0], 2),
            )
        if camera is not None and now - camera[0] <= self.stale_s:
            face, eyes_open, closure = camera[1]
            out.update(face=face, eyes_open=eyes_open, closure_ms=closure)
        return PiState(**out)

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True, name="pi-bridge")
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=2)

    def _loop(self) -> None:
        while not self._stop.is_set():
            started = self.clock()
            self.poll_once()
            self._stop.wait(max(0.0, self.period_s - (self.clock() - started)))


def pi_urls(host: str, runtime_port: int = 8090, camera_port: int = 8080) -> tuple[str, str]:
    h = f"[{host}]" if ":" in host else host
    return f"http://{h}:{runtime_port}/alert", f"http://{h}:{camera_port}/status"


def vehicle_url_for(alert_url: str) -> str:
    """The runtime serves POST /vehicle next to GET /alert."""
    return alert_url.rsplit("/", 1)[0] + "/vehicle"
