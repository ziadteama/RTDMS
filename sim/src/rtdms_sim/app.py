"""Phase 0: drive a CARLA car with a PlayStation pad (or the keyboard) from a cockpit view.

Run the CARLA server first (CarlaUE4.exe), then `rtdms-sim`. CARLA runs in synchronous mode at a
fixed step paced to wall-clock time, so a run is repeatable and the car moves at real speed.

Pad (SDL game-controller layout, so DualShock 4 and DualSense read the same):
  left stick = steer, R2 = throttle, L2 = brake, Cross = reverse, Triangle = camera,
  Options = reset car.  Keyboard: W/S/A/D, Q = reverse, C = camera, R = reset, Esc = quit.
"""

from __future__ import annotations

import argparse
import math
import queue
from dataclasses import dataclass

import carla
import numpy as np
import pygame
from pygame._sdl2 import controller as sdl_controller

from .controller import Controls, InputShaper, RawInput

CAMERAS = {  # relative to the car; y < 0 = left seat (left-hand drive)
    "cockpit": carla.Transform(carla.Location(x=0.15, y=-0.36, z=1.25), carla.Rotation(pitch=-4)),
    "chase": carla.Transform(carla.Location(x=-6.5, z=2.6), carla.Rotation(pitch=-12)),
}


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


def parse_args(argv: list[str] | None = None) -> Args:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--host", default="localhost")
    p.add_argument("--port", type=int, default=2000)
    p.add_argument("--map", default="Town04_Opt", help="Town04 = highway loop (default)")
    p.add_argument("--res", default="1280x720")
    p.add_argument("--hz", type=int, default=30, help="simulation and display rate")
    p.add_argument("--spawn", type=int, help="spawn point index (default: an inner highway lane)")
    p.add_argument("--vehicle", default="vehicle.tesla.model3")
    p.add_argument("--frames", type=int, default=0, help="quit after N frames (0 = run until Esc)")
    p.add_argument("--screenshot", help="save the last frame here (with --frames)")
    a = p.parse_args(argv)
    w, h = (int(v) for v in a.res.lower().split("x"))
    return Args(a.host, a.port, a.map, w, h, a.hz, a.spawn, a.vehicle, a.frames, a.screenshot)


def same_direction_lanes(wp: carla.Waypoint) -> tuple[int, int]:
    """(driving lanes to the left, to the right) going the same way as wp."""
    counts = []
    for step in ("get_left_lane", "get_right_lane"):
        n, cur = 0, wp
        while (nxt := getattr(cur, step)()) is not None and nxt.lane_type == carla.LaneType.Driving \
                and (nxt.lane_id > 0) == (wp.lane_id > 0):
            n, cur = n + 1, nxt
        counts.append(n)
    return counts[0], counts[1]


def pick_spawn(world_map: carla.Map, index: int | None) -> carla.Transform:
    points = world_map.get_spawn_points()
    if index is not None:
        return points[index]
    for t in points:  # first inner lane of a 4-lane carriageway = the Town04 highway
        left, right = same_direction_lanes(world_map.get_waypoint(t.location))
        if left >= 1 and right >= 1 and left + right >= 3:
            return t
    return points[0]


class Pad:
    """The first connected game controller, hot-plugged; None-safe when there is none."""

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


class Hud:
    def __init__(self) -> None:
        self.big = pygame.font.SysFont("consolas", 40, bold=True)
        self.small = pygame.font.SysFont("consolas", 18)

    def draw(self, surf: pygame.Surface, speed_kmh: float, c: Controls, reverse: bool,
             source: str, fps: float, map_name: str) -> None:
        w, h = surf.get_size()
        panel = pygame.Surface((300, 150), pygame.SRCALPHA)
        panel.fill((0, 0, 0, 140))
        surf.blit(panel, (16, h - 166))
        surf.blit(self.big.render(f"{speed_kmh:5.0f} km/h", True, (255, 255, 255)), (28, h - 156))
        gear = "R" if reverse else "D"
        info = f"gear {gear}   {source}"
        surf.blit(self.small.render(info, True, (200, 200, 200)), (28, h - 108))
        self._bar(surf, 28, h - 82, c.throttle, (60, 200, 90), "THR")
        self._bar(surf, 28, h - 60, c.brake, (220, 70, 60), "BRK")
        cx = 28 + 40 + 100  # steering: centre-anchored
        pygame.draw.rect(surf, (80, 80, 80), (68, h - 38, 200, 12))
        x = cx + int(c.steer * 100)
        pygame.draw.rect(surf, (90, 160, 255), (min(cx, x), h - 38, abs(x - cx) or 2, 12))
        surf.blit(self.small.render("STR", True, (200, 200, 200)), (28, h - 40))
        surf.blit(self.small.render(f"{fps:4.1f} fps  {map_name}", True, (200, 200, 200)),
                  (w - 230, 12))

    def _bar(self, surf: pygame.Surface, x: int, y: int, v: float, color: tuple[int, int, int],
             label: str) -> None:
        surf.blit(self.small.render(label, True, (200, 200, 200)), (x, y - 2))
        pygame.draw.rect(surf, (80, 80, 80), (x + 40, y, 200, 12))
        pygame.draw.rect(surf, color, (x + 40, y, int(200 * v), 12))


class Sim:
    def __init__(self, a: Args) -> None:
        self.a = a
        self.client = carla.Client(a.host, a.port)
        self.client.set_timeout(120.0)
        world = self.client.get_world()
        if a.map not in world.get_map().name:
            print(f"loading {a.map} ...")
            world = self.client.load_world(a.map)
        self.world = world
        self.original_settings = world.get_settings()
        s = world.get_settings()
        s.synchronous_mode, s.fixed_delta_seconds = True, 1.0 / a.hz
        world.apply_settings(s)

        self.spawn = pick_spawn(world.get_map(), a.spawn)
        bp = world.get_blueprint_library().find(a.vehicle)
        bp.set_attribute("role_name", "hero")
        self.car = world.spawn_actor(bp, self.spawn)
        self.camera: carla.Sensor | None = None
        self.frames: queue.Queue[carla.Image] = queue.Queue()
        self.view = "cockpit"
        self.attach_camera()

    def attach_camera(self) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.camera.destroy()
        bp = self.world.get_blueprint_library().find("sensor.camera.rgb")
        bp.set_attribute("image_size_x", str(self.a.width))
        bp.set_attribute("image_size_y", str(self.a.height))
        bp.set_attribute("fov", "100" if self.view == "cockpit" else "90")
        self.camera = self.world.spawn_actor(bp, CAMERAS[self.view], attach_to=self.car)
        self.frames = queue.Queue()  # tick() drains it up to the current frame
        self.camera.listen(self.frames.put)

    def toggle_view(self) -> None:
        self.view = "chase" if self.view == "cockpit" else "cockpit"
        self.attach_camera()

    def reset_car(self) -> None:
        self.car.set_transform(self.spawn)
        self.car.set_target_velocity(carla.Vector3D())
        self.car.set_target_angular_velocity(carla.Vector3D())

    def speed_kmh(self) -> float:
        v = self.car.get_velocity()
        return 3.6 * math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)

    def tick(self) -> np.ndarray | None:
        frame = self.world.tick()
        try:
            while True:
                img = self.frames.get(timeout=2.0)
                if img.frame >= frame:
                    break
        except queue.Empty:
            return None
        bgra = np.frombuffer(img.raw_data, dtype=np.uint8).reshape(img.height, img.width, 4)
        return bgra[:, :, 2::-1]  # BGRA → RGB

    def close(self) -> None:
        if self.camera is not None:
            self.camera.stop()
        actors = [a for a in (self.camera, self.car) if a is not None]
        self.client.apply_batch_sync([carla.command.DestroyActor(a) for a in actors])
        self.world.apply_settings(self.original_settings)  # never leave the server frozen in sync


def main(argv: list[str] | None = None) -> None:
    a = parse_args(argv)
    pygame.init()
    screen = pygame.display.set_mode((a.width, a.height), pygame.HWSURFACE | pygame.DOUBLEBUF)
    pygame.display.set_caption("RTDMS driving sim")
    pad, hud, shaper, clock = Pad(), Hud(), InputShaper(), pygame.time.Clock()
    sim = Sim(a)
    map_name = sim.world.get_map().name.split("/")[-1]
    reverse, n = False, 0
    try:
        running = True
        while running:
            for e in pygame.event.get():
                if e.type == pygame.QUIT or (e.type == pygame.KEYDOWN and e.key == pygame.K_ESCAPE):
                    running = False
                elif e.type == pygame.CONTROLLERDEVICEADDED and pad.dev is None:
                    pad.open_first()
                elif (e.type == pygame.CONTROLLERBUTTONDOWN and e.button == pygame.CONTROLLER_BUTTON_A) \
                        or (e.type == pygame.KEYDOWN and e.key == pygame.K_q):
                    reverse = not reverse
                elif (e.type == pygame.CONTROLLERBUTTONDOWN and e.button == pygame.CONTROLLER_BUTTON_Y) \
                        or (e.type == pygame.KEYDOWN and e.key == pygame.K_c):
                    sim.toggle_view()
                elif (e.type == pygame.CONTROLLERBUTTONDOWN
                      and e.button == pygame.CONTROLLER_BUTTON_START) \
                        or (e.type == pygame.KEYDOWN and e.key == pygame.K_r):
                    sim.reset_car()
                    shaper.reset()
                    reverse = False

            raw = pad.read() or keyboard_input()
            speed = sim.speed_kmh()
            c = shaper.update(raw, speed, 1.0 / a.hz)
            sim.car.apply_control(
                carla.VehicleControl(throttle=c.throttle, steer=c.steer, brake=c.brake,
                                     reverse=reverse)
            )
            rgb = sim.tick()
            if rgb is not None:
                pygame.surfarray.blit_array(screen, rgb.swapaxes(0, 1))
            hud.draw(screen, speed, c, reverse, pad.name, clock.get_fps(), map_name)
            pygame.display.flip()
            clock.tick(a.hz)  # pace sim time to wall-clock time

            n += 1
            if a.frames and n >= a.frames:
                running = False
        if a.screenshot:
            pygame.image.save(screen, a.screenshot)
    finally:
        sim.close()
        pygame.quit()


if __name__ == "__main__":
    main()
