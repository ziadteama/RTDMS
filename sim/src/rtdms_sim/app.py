"""Drive a CARLA car with a PlayStation pad while the RTDMS driver monitor watches you.

Run the CARLA server first (CarlaUE4.exe), then:
  python -m rtdms_sim.app --pi 10.42.0.1        # real Pi (runtime :8090, camera :8080)
  python -m rtdms_sim.app --fake-pi             # no hardware: F-keys play the driver
  python -m rtdms_sim.app --fake-pi unresponsive  # scripted fake driver
  python -m rtdms_sim.app                       # just drive, no DMS

Pad (SDL game-controller layout, so DualShock 4 and DualSense read the same):
  left stick = steer, R2 = throttle, L2 = brake, Triangle = camera, Options = reset car,
  Square = calibrate.  Keyboard: W/S/A/D, C = camera, R = reset, K = calibrate,
  H = engineering details, P = phone panel (with --phone), V = save the dash cam's last 15 s,
  Esc = quit.
Reverse: stop, let go of the brake, press it again (R2 / W goes back to D). Or Cross / Q at a
  stop, then use the throttle. The cockpit view turns into a rear camera meanwhile.
Dash cam: a hard crash saves 15 s before + 5 s after to D:\\RTDMS-dashcam (--dashcam DIR).
Fake-Pi driver keys: F1 eyes shut, F2 phone call, F3 texting, F4 drowsy, F5 looking away,
  F6 face out of view, F7 watch "I'm OK", F8 watch worn, F9 eating / drinking.
"""

from __future__ import annotations

import argparse
import json
import threading
import time
from dataclasses import dataclass, replace
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.request import Request, urlopen

import numpy as np
import pygame
from pygame._sdl2 import controller as sdl_controller

from .bridge import PiBridge, pi_urls, vehicle_url_for
from .camera_view import DriverCam
from .controller import Gearbox, RawInput
from .dashcam import DashCam
from .drive import Drive, Sim, StepOut, ground_px
from .explain import Announcer, Situation, actions, describe, known_phrases
from .hud import AMBER, GREEN, RED, Banner, Hud
from .phone import DemoPhone, PhoneScreen
from .reactions import Mode
from .replay_clips import Moment, render_clips
from .sound import Sound
from .world_extras import Collisions, geolocation, release_traffic, set_weather, spawn_traffic

DRIVER_KEYS = {  # key → driver field toggled on the fake Pi ("ack" is a momentary press)
    pygame.K_F1: "eyes_closed",
    pygame.K_F2: "call",
    pygame.K_F3: "texting",
    pygame.K_F4: "drowsy",
    pygame.K_F5: "distracted",
    pygame.K_F6: "face",
    pygame.K_F7: "ack",
    pygame.K_F8: "worn",
    pygame.K_F9: "eating",
}
MOUSE = (pygame.MOUSEBUTTONDOWN, pygame.MOUSEBUTTONUP)
CRASH_IMPULSE = 2000.0  # N·s; lighter scrapes do not raise the crash banner
DEFAULT_LOG_DIR = Path(__file__).resolve().parents[2] / "sessions"
DEFAULT_DASHCAM_DIR = Path("D:/RTDMS-dashcam")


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
    traffic: int
    weather: str | None
    record: str | None
    break_after_s: float
    scripted_driver: bool
    fullscreen: bool
    no_cam: bool
    dashcam: str | None
    no_sound: bool = False
    phone: str | None = None


def parse_args(argv: list[str] | None = None) -> Args:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--host", default="localhost", help="CARLA server host")
    p.add_argument("--port", type=int, default=2000)
    p.add_argument("--map", default="Town04_Opt", help="Town04 = highway loop (default)")
    p.add_argument("--res", default="1280x720")
    p.add_argument("--fullscreen", action="store_true", help="full screen at the desktop size")
    p.add_argument(
        "--no-cam",
        action="store_true",
        help="hide the driver-cam panel (camera stream, Calibrate / Reset buttons)",
    )
    p.add_argument("--hz", type=int, default=30, help="simulation and display rate")
    p.add_argument("--spawn", type=int, help="spawn point index (default: an inner highway lane)")
    p.add_argument("--vehicle", default="vehicle.tesla.model3")
    p.add_argument("--frames", type=int, default=0, help="quit after N frames (0 = run until Esc)")
    p.add_argument("--screenshot", help="save the last frame here (with --frames)")
    p.add_argument("--pi", help="Pi address: reads :8090/alert and :8080/status")
    p.add_argument("--alert-url", help="override the fusion /alert URL")
    p.add_argument("--camera-url", help="override the camera /status URL")
    p.add_argument(
        "--fake-pi",
        nargs="?",
        const="none",
        metavar="SCENARIO",
        help="run a fake Pi in-process (real fusion code); F-keys play the driver",
    )
    p.add_argument(
        "--driver-keys",
        action="store_true",
        help="send F-key driver changes to a separately started fake Pi",
    )
    p.add_argument(
        "--traffic",
        type=int,
        default=0,
        metavar="N",
        help="N autopilot cars around you (Traffic Manager)",
    )
    p.add_argument("--weather", help="CARLA weather preset, e.g. ClearNight, HardRainNoon")
    p.add_argument(
        "--record",
        metavar="FILE",
        help="CARLA recorder file for replays (absolute path on the CARLA machine)",
    )
    p.add_argument(
        "--break-after-s",
        type=float,
        default=2 * 3600.0,
        help="fake Pi: drive time before the break reminder (default 2 h)",
    )
    p.add_argument(
        "--scripted-driver",
        action="store_true",
        help="with --fake-pi: the runner's scripted driver drives (demo without a pad);"
        " it shuts its eyes when the fake driver does",
    )
    p.add_argument(
        "--no-vehicle",
        action="store_true",
        help="do not send driving-behaviour reports to the Pi (POST /vehicle)",
    )
    p.add_argument(
        "--log",
        nargs="?",
        const=str(DEFAULT_LOG_DIR),
        metavar="DIR",
        help=f"log every tick to a CSV from the start (default dir {DEFAULT_LOG_DIR});"
        " Share / L toggles logging while driving",
    )
    p.add_argument(
        "--dashcam",
        default=str(DEFAULT_DASHCAM_DIR),
        metavar="DIR",
        help="dash cam (front + rear): on a crash (or V) save the last 15 s here"
        f" (default {DEFAULT_DASHCAM_DIR})",
    )
    p.add_argument("--no-dashcam", action="store_true", help="no dash cam")
    p.add_argument(
        "--no-sound", action="store_true", help="no buzzer or voice on the laptop speakers"
    )
    p.add_argument(
        "--phone",
        nargs="?",
        const="usb",
        choices=("usb", "demo"),
        help="show the Sahi app in the window (P hides it): your phone over USB, or `demo` = the "
        "app's web build, no phone needed; it follows the alerts and never sends an SOS",
    )
    a = p.parse_args(argv)
    w, h = (int(v) for v in a.res.lower().split("x"))
    if a.scripted_driver and a.fake_pi is None:
        p.error("--scripted-driver needs --fake-pi")
    if a.phone == "demo" and a.fake_pi is None and not (a.pi or a.alert_url):
        p.error("--phone demo needs --pi, --alert-url or --fake-pi")
    return Args(
        a.host,
        a.port,
        a.map,
        w,
        h,
        a.hz,
        a.spawn,
        a.vehicle,
        a.frames,
        a.screenshot,
        a.pi,
        a.alert_url,
        a.camera_url,
        a.fake_pi,
        a.driver_keys,
        a.log,
        a.no_vehicle,
        a.traffic,
        a.weather,
        a.record,
        a.break_after_s,
        a.scripted_driver,
        a.fullscreen,
        a.no_cam,
        None if a.no_dashcam else a.dashcam,
        a.no_sound,
        a.phone,
    )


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
        keys=True,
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
        return "driving: learning your baseline"
    if v.sdlp_m is None:
        return f"driving: {v.quality}"
    ratio = f" x{v.sdlp_ratio:.1f}" if v.sdlp_ratio is not None else ""
    return (
        f"driving: {v.quality} SDLP {v.sdlp_m:.2f} m{ratio} rev {v.reversals_per_min or 0:.0f}/min"
    )


def situation_now(
    out: StepOut, took_over_until: float, crash: str | None, sim: Sim | None = None
) -> Situation | None:
    """What to tell the driver this tick (banner, voice, gaze warning)."""
    position = ""
    if out.reaction.mode is Mode.STOPPED and sim is not None:
        lat, lon = geolocation(sim.map, sim.car.get_location())
        position = f" Position {lat:.5f}, {lon:.5f} goes with the SOS."
    return describe(
        out.reaction,
        out.pi,
        out.move,
        out.pullover.phase.value if out.pullover else "",
        out.assisting,
        out.t < took_over_until,
        crash,
        position,
    )


def rear_guides(
    size: tuple[int, int],
) -> list[tuple[list[tuple[float, float]], tuple[int, int, int]]]:
    """Parking lines for the rear camera: 0.5-1, 1-2 and 2-4 m behind, just wider than the car."""
    out = []
    for near, far, color in ((2.0, 4.0, GREEN), (1.0, 2.0, AMBER), (0.5, 1.0, RED)):
        corners = ((near, -1.05), (far, -1.05), (far, 1.05), (near, 1.05))
        pts = [p for p in (ground_px(b, r, size) for b, r in corners) if p is not None]
        if len(pts) > 1:
            out.append((pts, color))
    return out


def draw_camera(screen: pygame.Surface, bgra: np.ndarray, mirror: bool) -> None:
    """The road picture; the rear camera is mirrored, so left stays left."""
    h, w = bgra.shape[:2]
    img = pygame.image.frombuffer(memoryview(bgra).cast("B"), (w, h), "BGRA")
    img.set_alpha(None)  # opaque: copied, not blended
    screen.blit(pygame.transform.flip(img, True, False) if mirror else img, (0, 0))


def main(argv: list[str] | None = None) -> None:
    a = parse_args(argv)
    fake = None
    bridge: PiBridge | None = None
    driver_url = None
    if a.fake_pi is not None:
        from .fake_pi import SCENARIOS, FakePi, serve  # needs dms_fusion

        fake = FakePi(SCENARIOS[a.fake_pi], break_first_s=a.break_after_s)
        serve(fake, "127.0.0.1", 8090, 8080)
        alert_url, camera_url = pi_urls("127.0.0.1")
        bridge = PiBridge(alert_url, camera_url, vehicle_url=vehicle_url_for(alert_url))
    elif a.pi or a.alert_url:
        alert_url, camera_url = pi_urls(a.pi) if a.pi else (a.alert_url, None)
        alert_url = a.alert_url or alert_url
        bridge = PiBridge(
            alert_url,
            a.camera_url or camera_url,
            vehicle_url=None if a.no_vehicle else vehicle_url_for(alert_url),
        )
        if a.driver_keys:
            driver_url = (a.alert_url or alert_url).rsplit("/", 1)[0] + "/driver"
    if bridge is not None:
        bridge.start()
    driver = DriverControl(fake, driver_url)

    pygame.init()
    flags = pygame.HWSURFACE | pygame.DOUBLEBUF
    if a.fullscreen:
        info = pygame.display.Info()
        a = replace(a, width=info.current_w, height=info.current_h)
        flags |= pygame.FULLSCREEN
    screen = pygame.display.set_mode((a.width, a.height), flags)
    # Full screen can come out at another size than asked (display scaling): the camera must match.
    a = replace(a, width=screen.get_width(), height=screen.get_height())
    pygame.display.set_caption("RTDMS driving sim")
    pad, hud, clock = Pad(), Hud(a.height), pygame.time.Clock()
    sound, announcer = Sound(not a.no_sound), Announcer()
    sound.prepare(known_phrases())
    pygame.mouse.set_visible(True)  # the driver-cam buttons are clickable
    sim = Sim(a.host, a.port, a.map, a.hz, a.spawn, a.vehicle, (a.width, a.height))
    try:  # any setup failure must still hand the server back unfrozen and empty
        night = set_weather(sim.world, a.weather) if a.weather else False
        if night:
            sim.attach_camera()  # again: the exposure depends on the light
        drive = Drive(sim, bridge, headlights=night)
        if a.traffic:
            sim.extra_actors += spawn_traffic(sim.client, sim.world, sim.spawn.location, a.traffic)
            sim.tick()
        collisions = Collisions()
        sim.extra_actors.append(collisions.attach(sim.world, sim.car))
        # The recorder logs every actor each tick: the road dash cam clips are rendered from it
        # after the drive, so no camera films the road while you drive.
        rec_path = Path(a.record) if a.record else None
        if rec_path is None and a.dashcam:
            Path(a.dashcam).mkdir(parents=True, exist_ok=True)
            rec_path = Path(a.dashcam).resolve() / f"drive_{datetime.now():%Y%m%d-%H%M%S}.log"
        rec_t0 = sim.sim_time
        if rec_path is not None:
            print("CARLA recorder:", sim.client.start_recorder(str(rec_path), True))
    except BaseException:
        if a.traffic:
            release_traffic(sim.client)
        sim.close()
        pygame.quit()
        raise
    crash_until, seen_crashes = 0.0, 0
    robot = None
    if a.scripted_driver:
        from .runner import ScriptedDriver

        robot = ScriptedDriver(drive, cruise_kmh=100.0)
    map_name = sim.map.name.split("/")[-1]
    gear, guides = Gearbox(), rear_guides((a.width, a.height))
    n, took_over_until, fps_sum = 0, 0.0, 0.0
    note, note_until = "", 0.0

    def reset_all() -> None:
        nonlocal gear, crash_until, took_over_until
        drive.reset()
        gear, crash_until, took_over_until = Gearbox(), 0.0, 0.0

    def toggle_lane() -> None:
        nonlocal note, note_until
        drive.lane_keep = not drive.lane_keep
        on = "Lane assist on: the car stays in its lane until you steer"
        note, note_until = on if drive.lane_keep else "Lane assist off: you steer", now() + 2.5

    cam = None
    if not a.no_cam and bridge is not None and bridge.camera_url:
        base = bridge.camera_url.rsplit("/", 1)[0]
        cam = DriverCam(f"{base}/stream.mjpg", f"{base}/calibrate", reset_all, toggle_lane)
    phone, show_phone, gps_at = None, True, 0.0
    if a.phone == "demo" and bridge is not None:
        phone = DemoPhone(hud.phone_box().size, bridge.alert_url, bridge.camera_url or "")
    elif a.phone:
        phone = PhoneScreen(hud.phone_box().size)
    if phone is not None:
        phone.start()
    dashcam = DashCam(Path(a.dashcam)) if a.dashcam else None
    moments: list[Moment] = []  # road clips to render from the recorder log when the drive ends

    def mark(label: str) -> None:
        when = dashcam.trigger(label) if dashcam is not None else None
        if when is not None:
            moments.append(Moment(sim.sim_time - rec_t0, label, when))

    if dashcam is not None and cam is not None and cam.reader is not None:
        cam.reader.on_frame = lambda jpeg: dashcam.keep_jpeg("driver", jpeg)  # kept as it comes
    log_meta = {"pad": pad.name, "fake_pi": a.fake_pi, "pi": a.pi or a.alert_url}

    def toggle_log() -> None:
        if drive.log is None:
            log = drive.start_log(Path(a.log or DEFAULT_LOG_DIR), log_meta)
            print(f"logging to {log.path}")
        else:
            drive.stop_log()

    if a.log:
        toggle_log()
    now = time.monotonic
    try:
        running = True
        while running:
            for e in pygame.event.get():
                pad_btn = e.button if e.type == pygame.CONTROLLERBUTTONDOWN else None
                key = e.key if e.type == pygame.KEYDOWN else None
                if phone is not None and show_phone and e.type in MOUSE and e.button == 1:
                    box = hud.phone_box()
                    if box.collidepoint(e.pos):
                        x, y = (e.pos[0] - box.x) / box.w, (e.pos[1] - box.y) / box.h
                        phone.click(x, y, e.type == pygame.MOUSEBUTTONDOWN)
                if e.type == pygame.QUIT or key == pygame.K_ESCAPE:
                    running = False
                elif e.type == pygame.CONTROLLERDEVICEADDED and pad.dev is None:
                    pad.open_first()
                elif pad_btn == pygame.CONTROLLER_BUTTON_A or key == pygame.K_q:
                    if robot is None and not gear.toggle(sim.speed_mps() * 3.6):
                        note, note_until = "Stop the car first, then shift to reverse", now() + 2.5
                elif pad_btn == pygame.CONTROLLER_BUTTON_RIGHTSHOULDER or key == pygame.K_e:
                    toggle_lane()
                elif pad_btn == pygame.CONTROLLER_BUTTON_Y or key == pygame.K_c:
                    sim.toggle_view()
                elif pad_btn == pygame.CONTROLLER_BUTTON_START or key == pygame.K_r:
                    if cam is not None:
                        cam.do_reset()
                    else:
                        reset_all()
                elif (pad_btn == pygame.CONTROLLER_BUTTON_X or key == pygame.K_k) and cam:
                    cam.start_calibration()
                elif e.type == pygame.MOUSEBUTTONDOWN and e.button == 1 and cam is not None:
                    cam.click(e.pos)
                elif key == pygame.K_h:
                    hud.details = not hud.details
                elif key == pygame.K_p:
                    show_phone = not show_phone
                elif key == pygame.K_v and dashcam is not None:
                    mark("manual")
                elif pad_btn == pygame.CONTROLLER_BUTTON_BACK or key == pygame.K_l:
                    toggle_log()
                elif key in DRIVER_KEYS:
                    driver.toggle(DRIVER_KEYS[key])

            raw = pad.read() or keyboard_input()
            if robot is not None and fake is not None:
                d = fake.snapshot()[2]
                raw = robot.input(bool(d["face"] and not d["eyes_closed"]))
            else:  # the driver has the pedals unless the car took over
                driving = drive.machine.mode in (Mode.NORMAL, Mode.CAPPED)
                raw = gear.update(raw, sim.speed_mps() * 3.6, driving)
            sim.set_reversing(gear.reverse)
            out = drive.step(raw, gear.reverse)
            if out.reaction.took_over:
                took_over_until = out.t + 3.0
            if len(collisions.events) > seen_crashes:
                seen_crashes = len(collisions.events)
                if collisions.events[-1][2] > CRASH_IMPULSE:
                    crash_until = out.t + 5.0
                    mark("crash")
                    if bridge is not None:
                        bridge.report_crash()  # Pi: crash emergency -> the phone's crash SOS
            if out.frame is not None:
                draw_camera(screen, out.frame, mirror=sim.rear_view)
            crash = collisions.events[-1][1] if out.t < crash_until else None
            if phone is not None and out.t >= gps_at:
                gps_at = out.t + 0.1  # the app's speed then counts up like the car's own
                phone.gps(*geolocation(sim.map, sim.car.get_location()), out.speed_kmh)
            sit = situation_now(out, took_over_until, crash, sim)
            said = announcer.update(out.t, sit)
            if said is not None:
                sound.say(said[0], out.t, urgent=said[1])
            pi = out.pi
            sound.set_buzzer(pi.pattern if pi is not None and pi.online else "none")
            sound.poll()
            hud.right_panel_w = DriverCam.panel_width(screen.get_width()) if cam else 0
            gaze = sit is not None and sit.gaze
            if gaze:
                hud.draw_gaze(screen, out.t)
            if sim.rear_view:
                how = "throttle to go back" if not gear.by_pedal else "brake pedal to go back"
                hud.draw_reversing(screen, guides, f"Reverse: {how}")
            elif now() < note_until:
                hud.note(screen, note)
            hud.draw_driving(
                screen,
                out.speed_kmh,
                out.applied,
                "P" if out.reaction.hand_brake else "R" if gear.reverse else "D",
                out.reaction,
                bool((out.move or out.pullover) and (out.move or out.pullover).right_blinker),
                out.assisting,
                out.t,
            )
            hud.draw_actions(
                screen,
                actions(
                    out.reaction,
                    pi,
                    out.speed_kmh,
                    out.move,
                    out.pullover.phase.value if out.pullover else "",
                    out.assisting,
                ),
                right=phone is not None and show_phone,
            )
            if phone is not None and show_phone:
                hud.draw_phone(screen, phone.latest(), phone.status)
            source = "scripted driver" if robot is not None else pad.name
            extra = [f"{clock.get_fps():.0f} fps, {map_name}, {source}", vehicle_line(out)]
            if fake:
                extra.append(f"fake driver: {', '.join(driver.active()) or 'normal'}")
            if drive.log is not None:
                extra.append(f"logging to {drive.log.path.name}")
            hud.draw_status(screen, out.pi, dashcam.status() if dashcam else None, extra)
            if sit is not None and not gaze:  # the gaze sign is its own banner
                hud.draw_banner(screen, Banner(sit.title, sit.detail, sit.color))
            if cam is not None:
                cam.lane_on = drive.lane_keep
                cam.draw(screen, out.pi, bridge.camera_info if bridge is not None else {})
            if dashcam is not None:
                dashcam.poll()
                if (saved := dashcam.toast()) is not None:
                    hud.note(screen, saved)
            if (
                sound.caption is not None
                and out.t - sound.caption[0] < 4 + len(sound.caption[1]) / 14
            ):
                hud.draw_caption(screen, sound.caption[1])
            pygame.display.flip()
            clock.tick(a.hz)  # pace sim time to wall-clock time

            n += 1
            fps_sum += clock.get_fps()
            if a.frames and n >= a.frames:
                running = False
        if a.screenshot:
            pygame.image.save(screen, a.screenshot)
        print(f"{n} frames, average {fps_sum / max(n, 1):.1f} fps at {a.width}x{a.height}")
    finally:
        sound.close()
        if dashcam is not None:
            dashcam.close()
        if cam is not None:
            cam.close()
        if phone is not None:
            phone.close()
        drive.stop_log()
        if bridge is not None:
            bridge.stop()
        if rec_path is not None:
            sim.client.stop_recorder()
        if a.traffic:
            release_traffic(sim.client)
        sim.close()
        if rec_path is not None and moments and dashcam is not None:
            save_road_clips(
                screen, sim.client, rec_path, moments, Path(a.dashcam or "."), a.weather
            )
        if rec_path is not None and not a.record:
            rec_path.unlink(missing_ok=True)  # our own log: only needed for the clips
        pygame.quit()


def save_road_clips(
    screen: pygame.Surface,
    client: Any,
    rec_path: Path,
    moments: list[Moment],
    folder: Path,
    weather: str | None,
) -> None:
    """Renders the front/rear clips after the drive, with a note on the screen meanwhile."""
    font = pygame.font.SysFont("segoeui", 28, bold=True)

    def show(i: int, n: int) -> None:
        screen.fill((15, 17, 22))
        text = f"Saving dash cam clips from the recording ({i} of {n})..."
        label = font.render(text, True, (235, 235, 235))
        screen.blit(label, label.get_rect(center=screen.get_rect().center))
        pygame.display.flip()

    try:
        for p in render_clips(client, rec_path, moments, folder, weather, progress=show):
            print(f"Dash cam saved: {p}")
    except RuntimeError as e:  # CARLA gone: the driver clips are still there
        print(f"Dash cam could not render the road clips: {e}")


if __name__ == "__main__":
    main()
