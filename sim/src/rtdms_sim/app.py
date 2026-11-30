"""Drive a CARLA car with a PlayStation pad while the RTDMS driver monitor watches you.

Run the CARLA server first (CarlaUE4.exe), then:
  python -m rtdms_sim.app --pi 10.42.0.1        # real Pi (runtime :8090, camera :8080)
  python -m rtdms_sim.app --fake-pi             # no hardware: F-keys play the driver
  python -m rtdms_sim.app --fake-pi unresponsive  # scripted fake driver
  python -m rtdms_sim.app                       # just drive, no DMS

Pad (SDL game-controller layout, so DualShock 4 and DualSense read the same):
  left stick = steer, R2 = throttle, L2 = brake, Cross = reverse, Triangle = camera,
  Options = reset car.  Keyboard: W/S/A/D, Q = reverse, C = camera, R = reset, Esc = quit.
Fake-Pi driver keys: F1 eyes shut, F2 phone call, F3 texting, F4 drowsy, F5 looking away,
  F6 face out of view, F7 watch "I'm OK", F8 watch worn.
"""

from __future__ import annotations

import argparse
import json
import threading
from dataclasses import dataclass
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import pygame
from pygame._sdl2 import controller as sdl_controller

from .bridge import PiBridge, pi_urls, vehicle_url_for
from .controller import RawInput
from .drive import Drive, Sim, StepOut
from .hud import Banner, Hud, alert_banner
from .reactions import Mode

DRIVER_KEYS = {  # key → driver field toggled on the fake Pi ("ack" is a momentary press)
    pygame.K_F1: "eyes_closed", pygame.K_F2: "call", pygame.K_F3: "texting",
    pygame.K_F4: "drowsy", pygame.K_F5: "distracted", pygame.K_F6: "face",
    pygame.K_F7: "ack", pygame.K_F8: "worn",
}
RED = (200, 30, 30)
DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "sessions"


@dataclass
class Args:
    host: str
    port: int
    map: str
    width: int
    height: int
    hz: int
    spawn: int | None
    vehicle: str
    frames: int
    screenshot: str | None
    pi: str | None
    alert_url: str | None
    camera_url: str | None
    fake_pi: str | None
    driver_keys: bool
    log: str | None
    no_vehicle: bool


def parse_args(argv: list[str] | None = None) -> Args:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--host", default="localhost", help="CARLA server host")
    p.add_argument("--port", type=int, default=2000)
    p.add_argument("--map", default="Town04_Opt", help="Town04 = highway loop (default)")
    p.add_argument("--res", default="1280x720")
    p.add_argument("--hz", type=int, default=30, help="simulation and display rate")
    p.add_argument("--spawn", type=int, help="spawn point index (default: an inner highway lane)")
    p.add_argument("--vehicle", default="vehicle.tesla.model3")
    p.add_argument("--frames", type=int, default=0, help="quit after N frames (0 = run until Esc)")
    p.add_argument("--screenshot", help="save the last frame here (with --frames)")
    p.add_argument("--pi", help="Pi address: reads :8090/alert and :8080/status")
    p.add_argument("--alert-url", help="override the fusion /alert URL")
    p.add_argument("--camera-url", help="override the camera /status URL")
    p.add_argument("--fake-pi", nargs="?", const="none", metavar="SCENARIO",
                   help="run a fake Pi in-process (real fusion code); F-keys play the driver")
    p.add_argument("--driver-keys", action="store_true",
                   help="send F-key driver changes to a separately started fake Pi")
    p.add_argument("--no-vehicle", action="store_true",
                   help="do not send driving-behaviour reports to the Pi (POST /vehicle)")
    p.add_argument("--log", nargs="?", const=str(DEFAULT_LOG_DIR), metavar="DIR",
                   help=f"log every tick to a CSV from the start (default dir {DEFAULT_LOG_DIR});"
                        " Share / L toggles logging while driving")
    a = p.parse_args(argv)
    w, h = (int(v) for v in a.res.lower().split("x"))
    return Args(a.host, a.port, a.map, w, h, a.hz, a.spawn, a.vehicle, a.frames, a.screenshot,
                a.pi, a.alert_url, a.camera_url, a.fake_pi, a.driver_keys, a.log, a.no_vehicle)


class Pad:
    """The first connected game controller, hot-plugged; None when there is none."""

    def __init__(self) -> None:
        sdl_controller.init()
        self.dev: sdl_controller.Controller | None = None
        self.open_first()

    def open_first(self) -> None:
        for i in range(sdl_controller.get_count()):
            if sdl_controller.is_controller(i):
                self.dev = sdl_controller.Controller(i)
                return

    @property
    def name(self) -> str:
        return self.dev.name if self.dev else "keyboard"

    def read(self) -> RawInput | None:
        if self.dev is None or not self.dev.attached():
            self.dev = None
            return None
        axis = self.dev.get_axis
        return RawInput(
            steer=axis(pygame.CONTROLLER_AXIS_LEFTX) / 32767.0,
            throttle=axis(pygame.CONTROLLER_AXIS_TRIGGERRIGHT) / 32767.0,
            brake=axis(pygame.CONTROLLER_AXIS_TRIGGERLEFT) / 32767.0,
        )


def keyboard_input() -> RawInput:
    k = pygame.key.get_pressed()
    return RawInput(
        steer=float(k[pygame.K_d] or k[pygame.K_RIGHT]) - float(k[pygame.K_a] or k[pygame.K_LEFT]),
        throttle=float(k[pygame.K_w] or k[pygame.K_UP]),
        brake=float(k[pygame.K_s] or k[pygame.K_DOWN]),
    )


class DriverControl:
    """F-keys → the fake Pi's virtual driver: in-process object or a separate fake Pi over HTTP."""

    def __init__(self, fake: Any | None, url: str | None) -> None:
        self.fake, self.url = fake, url

    def toggle(self, field: str) -> None:
        threading.Thread(target=self._toggle, args=(field,), daemon=True).start()

    def _toggle(self, field: str) -> None:
        try:
            if field == "ack":
                change: dict[str, Any] = {"ack": True}
            else:
                current = self.fake.snapshot()[2] if self.fake else self._get()
                value = current.get(field)
                change = {field: (not value) if isinstance(value, bool) else True}
            if self.fake:
                self.fake.set_driver(change)
            elif self.url:
                data = json.dumps(change).encode()
                urlopen(Request(self.url, data, {"Content-Type": "application/json"}), timeout=1)
        except (OSError, ValueError):
            pass

    def _get(self) -> dict[str, Any]:
        assert self.url
        with urlopen(self.url, timeout=1) as r:
            d = json.load(r)
        return d if isinstance(d, dict) else {}

    def active(self) -> list[str]:
        if not self.fake:
            return []
        d = self.fake.snapshot()[2]
        out = [k for k, v in d.items() if v is True and k != "face"]
        if d.get("face") is False:
            out.append("face out of view")
        return out


def vehicle_line(out: StepOut) -> str:
    v = out.vehicle
    if v is None:
        return "driving: -"
    if v.quality == "calibrating":
        return f"driving: learning your baseline ({v.valid_fraction:.0%} valid)"
    if v.sdlp_m is None:
        return f"driving: {v.quality}"
    ratio = f" x{v.sdlp_ratio:.1f}" if v.sdlp_ratio is not None else ""
    return (f"driving: {v.quality} SDLP {v.sdlp_m:.2f} m{ratio}"
            f" rev {v.reversals_per_min or 0:.0f}/min")


def car_banner(out: StepOut, took_over_until: float) -> Banner | None:
    """The car's own banner; falls back to the Pi's alert banner."""
    r, pi = out.reaction, out.pi
    offline = "" if pi is not None and pi.online else "  (DMS offline)"
    if r.mode is Mode.WAITING:
        return Banner("Driver not responding - car is holding the lane",
                      "Hazards on, slowing to 50 km/h. Open your eyes and steer to take over."
                      + offline, RED)
    if r.mode is Mode.PULLOVER:
        phase = out.pullover.phase.value if out.pullover else ""
        return Banner("EMERGENCY - car is stopping in the rightmost lane",
                      f"{phase} | SOS is being sent from the phone{offline}", RED)
    if r.mode is Mode.STOPPED:
        return Banner("Car stopped safely",
                      "Hazards on, park brake set, doors unlocked. Steer with eyes open to drive on."
                      + offline, RED)
    if out.t < took_over_until:
        return Banner("Driver took over", "Car control handed back", (40, 140, 70))
    b = alert_banner(pi) if pi is not None else None
    if b is not None and r.speed_cap_kmh is not None:
        return Banner(b.title, f"{b.detail} | speed limited to {r.speed_cap_kmh:.0f} km/h", b.color)
    return b


def main(argv: list[str] | None = None) -> None:
    a = parse_args(argv)
    fake = None
    bridge: PiBridge | None = None
    driver_url = None
    if a.fake_pi is not None:
        from .fake_pi import SCENARIOS, FakePi, serve  # needs dms_fusion

        fake = FakePi(SCENARIOS[a.fake_pi])
        serve(fake, "127.0.0.1", 8090, 8080)
        alert_url, camera_url = pi_urls("127.0.0.1")
        bridge = PiBridge(alert_url, camera_url, vehicle_url=vehicle_url_for(alert_url))
    elif a.pi or a.alert_url:
        alert_url, camera_url = pi_urls(a.pi) if a.pi else (a.alert_url, None)
        alert_url = a.alert_url or alert_url
        bridge = PiBridge(alert_url, a.camera_url or camera_url,
                          vehicle_url=None if a.no_vehicle else vehicle_url_for(alert_url))
        if a.driver_keys:
            driver_url = (a.alert_url or alert_url).rsplit("/", 1)[0] + "/driver"
    if bridge is not None:
        bridge.start()
    driver = DriverControl(fake, driver_url)

    pygame.init()
    screen = pygame.display.set_mode((a.width, a.height), pygame.HWSURFACE | pygame.DOUBLEBUF)
    pygame.display.set_caption("RTDMS driving sim")
    pad, hud, clock = Pad(), Hud(), pygame.time.Clock()
    sim = Sim(a.host, a.port, a.map, a.hz, a.spawn, a.vehicle, (a.width, a.height))
    drive = Drive(sim, bridge)
    map_name = sim.map.name.split("/")[-1]
    reverse, n, took_over_until = False, 0, 0.0
    log_meta = {"pad": pad.name, "fake_pi": a.fake_pi, "pi": a.pi or a.alert_url}

    def toggle_log() -> None:
        if drive.log is None:
            log = drive.start_log(Path(a.log or DEFAULT_LOG_DIR), log_meta)
            print(f"logging to {log.path}")
        else:
            drive.stop_log()

    if a.log:
        toggle_log()
    try:
        running = True
        while running:
            for e in pygame.event.get():
                pad_btn = e.button if e.type == pygame.CONTROLLERBUTTONDOWN else None
                key = e.key if e.type == pygame.KEYDOWN else None
                if e.type == pygame.QUIT or key == pygame.K_ESCAPE:
                    running = False
                elif e.type == pygame.CONTROLLERDEVICEADDED and pad.dev is None:
                    pad.open_first()
                elif pad_btn == pygame.CONTROLLER_BUTTON_A or key == pygame.K_q:
                    reverse = not reverse
                elif pad_btn == pygame.CONTROLLER_BUTTON_Y or key == pygame.K_c:
                    sim.toggle_view()
                elif pad_btn == pygame.CONTROLLER_BUTTON_START or key == pygame.K_r:
                    drive.reset()
                    reverse = False
                elif pad_btn == pygame.CONTROLLER_BUTTON_BACK or key == pygame.K_l:
                    toggle_log()
                elif key in DRIVER_KEYS:
                    driver.toggle(DRIVER_KEYS[key])

            raw = pad.read() or keyboard_input()
            out = drive.step(raw, reverse and drive.machine.mode is Mode.NORMAL)
            if out.reaction.took_over:
                took_over_until = out.t + 3.0
            if out.frame is not None:
                pygame.surfarray.blit_array(screen, out.frame.swapaxes(0, 1))
            hud.draw_driving(screen, out.speed_kmh, out.driver, reverse, pad.name,
                             out.reaction.speed_cap_kmh, out.reaction.mode.value)
            extra = [f"fake driver: {', '.join(driver.active()) or 'normal'}"] if fake else []
            extra.append(vehicle_line(out))
            if drive.log is not None:
                extra.append(f"REC {drive.log.path.name}")
            hud.draw_status(screen, out.pi, clock.get_fps(), map_name, extra)
            hud.draw_banner(screen, car_banner(out, took_over_until))
            pygame.display.flip()
            clock.tick(a.hz)  # pace sim time to wall-clock time

            n += 1
            if a.frames and n >= a.frames:
                running = False
        if a.screenshot:
            pygame.image.save(screen, a.screenshot)
    finally:
        drive.stop_log()
        if bridge is not None:
            bridge.stop()
        sim.close()
        pygame.quit()


if __name__ == "__main__":
    main()
