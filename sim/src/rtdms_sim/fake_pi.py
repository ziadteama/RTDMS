"""Fake Pi: a virtual driver run through the REAL fusion code, served on the Pi's endpoints.

Develop and test the car's reactions without the hardware. The alert timings come from
`dms_fusion` itself (EmergencyMonitor, decide, AlertPolicy, BreakReminder), so "eyes shut → MAX at
8 s → EMERGENCY 20 s later" here is the same as on the Pi.

  :8090  GET /alert   (Pi runtime shape)      POST /driver  {"eyes_closed": true, ...}
  :8080  GET /status  (camera server shape)   POST /vehicle (vehicle report, Phase 4)

  python -m rtdms_sim.fake_pi                       # manual: drive it with the sim's F-keys
  python -m rtdms_sim.fake_pi --scenario unresponsive
"""

from __future__ import annotations

import argparse
import inspect
import json
import threading
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, fields, replace
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from typing import Any

from dms_fusion import decide
from dms_fusion.break_reminder import BreakReminder
from dms_fusion.emergency import EmergencyInputs, EmergencyMonitor
from dms_fusion.policy import AlertPolicy

# The face pipeline calls a closure over 1.5 s a microsleep and reports DROWSY at once
# (models/face/src/dms_face/blink.py, ClosureKind.MICROSLEEP).
DROWSY_AFTER_CLOSED_MS = 1500.0
ACK_VALID_S = 2.0  # same as the Pi runtime (safety.py: ack_age_s <= 2.0)
VEHICLE_STALE_S = 3.0
FUSION_HAS_VEHICLE = "vehicle" in inspect.signature(decide).parameters


@dataclass(frozen=True, slots=True)
class Driver:
    """What the virtual driver is doing right now."""

    face: bool = True  # face in view of the camera
    eyes_closed: bool = False
    drowsy: bool = False  # face pipeline says "drowsy" (PERCLOS) without a long closure
    distracted: bool = False  # looking away
    call: bool = False
    texting: bool = False
    eating: bool = False  # eating or drinking (the IR camera's held-object check)
    worn: bool | None = None  # Garmin watch worn: shortens the emergency wait


DRIVER_KEYS = {f.name for f in fields(Driver)}

# (seconds from start, changes). Built-in scenarios for demos and the scenario runner.
SCENARIOS: dict[str, list[tuple[float, dict[str, Any]]]] = {
    "none": [],
    "unresponsive": [(10.0, {"eyes_closed": True})],
    "unresponsive_watch": [(0.0, {"worn": True}), (10.0, {"eyes_closed": True})],
    # Slumps out of view after WAITING began. A face lost before the 8 s trigger (eyes shut for at
    # least 1.5 s) keeps counting too: tests/test_fake_pi.py.
    "slump": [(10.0, {"eyes_closed": True}), (20.0, {"face": False})],
    "recover": [(10.0, {"eyes_closed": True}), (22.0, {"eyes_closed": False})],
    "drowsy": [(10.0, {"drowsy": True}), (40.0, {"drowsy": False})],
    "distracted": [(10.0, {"distracted": True}), (18.0, {"distracted": False})],
    "phone": [
        (10.0, {"call": True}),
        (25.0, {"call": False}),
        (35.0, {"texting": True}),
        (50.0, {"texting": False}),
    ],
    "eating": [(10.0, {"eating": True}), (30.0, {"eating": False})],
    "late_drowsy": [(230.0, {"drowsy": True})],  # after a driving baseline (runner)
}


class FakePi:
    def __init__(
        self,
        scenario: list[tuple[float, dict[str, Any]]] | None = None,
        clock: Callable[[], float] = time.monotonic,
        break_first_s: float = 2 * 3600.0,
    ) -> None:
        self.clock = clock
        self.t0 = clock()
        self.driver = Driver()
        self.timeline = sorted(scenario or [], key=lambda e: e[0])
        self.monitor = EmergencyMonitor()
        self.policy = AlertPolicy()
        self.reminder = BreakReminder(first_s=break_first_s)
        self.closed_since: float | None = None
        self.ack_at: float | None = None
        self.vehicle: tuple[float, dict[str, Any]] | None = None
        self.lock = threading.Lock()
        self.alert: dict[str, Any] = {"pattern": "none", "reasons": [], "t": 0.0, "t_src": "mono"}
        self.camera: dict[str, Any] = {}

    def set_driver(self, changes: dict[str, Any]) -> None:
        with self.lock:
            if changes.get("ack"):
                self.ack_at = self.clock()
            known = {k: v for k, v in changes.items() if k in DRIVER_KEYS}
            self.driver = replace(self.driver, **known)

    def set_vehicle(self, report: dict[str, Any]) -> None:
        with self.lock:
            self.vehicle = (self.clock(), report)

    def step(self) -> None:
        now = self.clock()
        with self.lock:
            while self.timeline and now - self.t0 >= self.timeline[0][0]:
                self.driver = replace(self.driver, **self.timeline.pop(0)[1])
            d = self.driver
            closed = d.face and d.eyes_closed
            if closed and self.closed_since is None:
                self.closed_since = now
            elif not closed:
                self.closed_since = None
            closure_ms = (
                (now - self.closed_since) * 1000.0 if self.closed_since is not None else 0.0
            )
            state = (
                "drowsy"
                if d.drowsy or closure_ms >= DROWSY_AFTER_CLOSED_MS
                else "distracted"
                if d.distracted
                else "alert"
            )
            ack = self.ack_at is not None and now - self.ack_at <= ACK_VALID_S
            status = self.monitor.update(
                now,
                EmergencyInputs(
                    closure_ms=closure_ms if d.face else None,
                    eyes_lost=not d.face,
                    ack=ack,
                    worn=d.worn,
                ),
            )
            kwargs: dict[str, Any] = {}
            if FUSION_HAS_VEHICLE and self.vehicle and now - self.vehicle[0] <= VEHICLE_STALE_S:
                kwargs["vehicle"] = self.vehicle[1]
            raw = decide(
                face={"state": state} if d.face else None,
                phone={"call": d.call, "texting": d.texting, "eating_drinking": d.eating},
                emergency=status,
                break_due=self.reminder.due(now, d.face),
                **kwargs,
            )
            out = self.policy.update(now, raw)
            alert: dict[str, Any] = {
                "pattern": out.decision.pattern.value,
                "reasons": list(out.decision.reasons)[:4],
                "t": round(now, 3),
                "t_src": "mono",
            }
            if out.decision.emergency:
                alert["emergency"] = out.decision.emergency
            if out.episode:
                alert["episode"] = out.episode
            self.alert = alert
            self.camera = {  # what the car and the Sahi app read of the camera server's /status
                "fps": 15.0,
                "face": d.face,
                "drowsiness": {
                    "state": state,
                    "face": d.face,
                    "calibrated": True,
                    "closure_ms": round(closure_ms) if d.face else None,
                    "openness": 0.0 if closed else 1.0,
                },
                "hybrid": {"face": d.face, "call": d.call, "texting": d.texting},
            }

    def snapshot(self) -> tuple[dict[str, Any], dict[str, Any], dict[str, Any]]:
        with self.lock:
            return dict(self.alert), dict(self.camera), asdict(self.driver)


def serve(
    pi: FakePi,
    host: str,
    runtime_port: int,
    camera_port: int,
    hz: float = 10.0,
    frames: Callable[[], tuple[int, bytes | None]] | None = None,
    on_calibrate: Callable[[], None] | None = None,
) -> list[ThreadingHTTPServer]:
    """`frames` (sequence, newest JPEG) adds the camera's /stream.mjpg; `on_calibrate` its
    POST /calibrate (empty body), as on the Pi's camera server."""

    def make_handler(
        routes_get: dict[str, Callable[[], dict[str, Any]]],
        routes_post: dict[str, Callable[[dict[str, Any]], None]],
        stream: Callable[[], tuple[int, bytes | None]] | None = None,
        calibrate: Callable[[], None] | None = None,
    ) -> type:
        class Handler(BaseHTTPRequestHandler):
            def log_message(self, format: str, *args: object) -> None:
                pass

            def reply(self, code: int, payload: dict[str, Any]) -> None:
                data = json.dumps(payload).encode()
                self.send_response(code)
                self.send_header("Content-Type", "application/json")
                self.send_header("Content-Length", str(len(data)))
                self.end_headers()
                self.wfile.write(data)

            def do_GET(self) -> None:  # noqa: N802
                if stream is not None and self.path == "/stream.mjpg":
                    self.stream_mjpeg(stream)
                    return
                route = routes_get.get(self.path)
                self.reply(200, route()) if route else self.reply(404, {"error": "not found"})

            def stream_mjpeg(self, frames: Callable[[], tuple[int, bytes | None]]) -> None:
                self.send_response(200)
                self.send_header("Content-Type", "multipart/x-mixed-replace; boundary=frame")
                self.send_header("Cache-Control", "no-store")
                self.end_headers()
                last = -1
                try:
                    while True:
                        seq, jpeg = frames()
                        if jpeg is None or seq == last:
                            time.sleep(0.01)
                            continue
                        last = seq
                        self.wfile.write(
                            b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
                            + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n"
                        )
                except (BrokenPipeError, ConnectionResetError, ConnectionAbortedError):
                    pass

            def do_POST(self) -> None:  # noqa: N802
                if calibrate is not None and self.path == "/calibrate":
                    calibrate()
                    self.reply(200, {"ok": True})
                    return
                route = routes_post.get(self.path)
                if route is None:
                    self.reply(404, {"error": "not found"})
                    return
                try:
                    size = int(self.headers.get("Content-Length", "0"))
                    body = json.loads(self.rfile.read(size)) if 0 < size <= 4096 else None
                    if not isinstance(body, dict):
                        raise ValueError("json object required")
                except ValueError:
                    self.reply(400, {"error": "bad body"})
                    return
                route(body)
                self.reply(200, {"ok": True})

        return Handler

    runtime = ThreadingHTTPServer(
        (host, runtime_port),
        make_handler(
            {"/alert": lambda: pi.snapshot()[0], "/driver": lambda: pi.snapshot()[2]},
            {"/driver": pi.set_driver, "/vehicle": pi.set_vehicle},
        ),
    )
    camera = ThreadingHTTPServer(
        (host, camera_port),
        make_handler({"/status": lambda: pi.snapshot()[1]}, {}, frames, on_calibrate),
    )
    servers = [runtime, camera]
    for s in servers:
        s.daemon_threads = True
        threading.Thread(target=s.serve_forever, daemon=True).start()

    def loop() -> None:
        while True:
            pi.step()
            time.sleep(1.0 / hz)

    threading.Thread(target=loop, daemon=True, name="fake-pi-fusion").start()
    return servers


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--scenario", choices=sorted(SCENARIOS), default="none")
    p.add_argument("--timeline", help='JSON file: [[seconds, {"eyes_closed": true}], ...]')
    p.add_argument("--host", default="127.0.0.1")
    p.add_argument("--runtime-port", type=int, default=8090)
    p.add_argument("--camera-port", type=int, default=8080)
    p.add_argument(
        "--break-after-s",
        type=float,
        default=2 * 3600.0,
        help="drive time before the break reminder (default 2 h)",
    )
    a = p.parse_args(argv)
    timeline = SCENARIOS[a.scenario]
    if a.timeline:
        with open(a.timeline, encoding="utf-8") as f:
            timeline = [(float(t), dict(c)) for t, c in json.load(f)]
    pi = FakePi(timeline, break_first_s=a.break_after_s)
    serve(pi, a.host, a.runtime_port, a.camera_port)
    print(
        f"fake Pi on {a.host}: runtime :{a.runtime_port}/alert, camera :{a.camera_port}/status"
        f" | scenario {a.timeline or a.scenario} | vehicle input to fusion: {FUSION_HAS_VEHICLE}"
    )
    last = None
    try:
        while True:
            alert, _, driver = pi.snapshot()
            line = (alert["pattern"], alert.get("emergency"), tuple(alert["reasons"]))
            if line != last:
                active = [k for k, v in driver.items() if v is True and k != "face"]
                print(
                    f"{time.monotonic() - pi.t0:6.1f}s  {alert['pattern']:<10} "
                    f"{alert.get('emergency') or '':<12} {', '.join(alert['reasons'])}"
                    f"  | driver: {', '.join(active) or 'normal'}"
                    f"{'' if driver['face'] else ', face out of view'}"
                )
                last = line
            time.sleep(0.1)
    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()
