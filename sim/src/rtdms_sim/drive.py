"""One simulation tick: read the DMS, decide what the car does, drive, step CARLA.

`Sim` owns the CARLA world (sync mode, car, camera). `Drive.step()` is shared by the
interactive app and the headless scenario runner; time comes from an injected clock so the runner
can use simulation time (repeatable, faster than real time).
"""

from __future__ import annotations

import math
import queue
import time
from collections.abc import Callable
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any

import carla
import numpy as np

from .autodrive import AutoDriver, LaneInfo, Lights, same_direction_lanes
from .bridge import PiBridge, PiState
from .controller import Controls, InputShaper, RawInput, deadzone
from .driving_metrics import DrivingMetrics, Sample, VehicleReport
from .log import SessionLog
from .pullover import (
    MoveCommand,
    PulloverCommand,
    PulloverInputs,
    PulloverPlanner,
    RightLaneMover,
    ramp,
)
from .reactions import Mode, Reaction, ReactionMachine
from .world_extras import clear_leftovers

VIEWS = ("bonnet", "chase", "cockpit")  # the camera button goes round these
CAMERAS = {  # relative to the car; y < 0 = left seat (left-hand drive)
    # at the windscreen, ahead of CARLA's low-poly interior (its mirror blocks a lot of road)
    "bonnet": carla.Transform(carla.Location(x=0.62, z=1.36), carla.Rotation(pitch=-3)),
    "cockpit": carla.Transform(carla.Location(x=0.15, y=-0.36, z=1.25), carla.Rotation(pitch=-4)),
    "chase": carla.Transform(carla.Location(x=-6.5, z=2.6), carla.Rotation(pitch=-12)),
    "rear": carla.Transform(carla.Location(x=-2.45, z=1.05), carla.Rotation(yaw=180, pitch=-22)),
}
FOV = {"bonnet": 90.0, "cockpit": 100.0, "chase": 90.0, "rear": 110.0}
CAMERA_LOOK = {  # the driver's view; CARLA's defaults come out grey, overexposed and smeared
    "motion_blur_intensity": "0.12",
    "exposure_compensation": "-0.55",  # in stops
    "slope": "0.95",  # tone curve: more contrast
    "temp": "6800",  # white balance, a touch warmer
}
NIGHT_EXPOSURE = "0.8"  # with the day setting the road disappears in the dark
DASHCAMS = {  # name: (mount, image size, fov) - a dual dash cam, rendered after the drive
    "front": (
        carla.Transform(carla.Location(x=0.55, z=1.42), carla.Rotation(pitch=2)),
        (1280, 720),
        120,
    ),
    "rear": (
        carla.Transform(carla.Location(x=-1.9, z=1.3), carla.Rotation(yaw=180, pitch=-2)),
        (960, 540),
        120,
    ),
}
WAITING_DECEL = 1.0  # m/s², easing to the WAITING speed
LANE_ASSIST_HANDS_OFF = 0.15  # |stick| below this = hands off (after the deadzone)
LANE_ASSIST_BEND = 5.0  # m/s² sideways: hands off, the car slows for bends sharper than this


def ground_px(back_m: float, right_m: float, size: tuple[int, int]) -> tuple[float, float] | None:
    """Where a point on the ground shows up in the (mirrored) rear view: `back_m` behind the
    rear camera, `right_m` to the car's right. None when it is behind the lens."""
    mount = CAMERAS["rear"]
    tilt, high = math.radians(-mount.rotation.pitch), mount.location.z
    depth = back_m * math.cos(tilt) + high * math.sin(tilt)
    down = high * math.cos(tilt) - back_m * math.sin(tilt)
    if depth <= 0.1:
        return None
    f = size[0] / 2 / math.tan(math.radians(FOV["rear"] / 2))
    return size[0] / 2 + f * right_m / depth, size[1] / 2 + f * down / depth


def pick_spawn(world_map: carla.Map, index: int | None) -> carla.Transform:
    points = world_map.get_spawn_points()
    if index is not None:
        return points[index]
    for t in points:  # first inner lane of a 4-lane carriageway = the Town04 highway
        left, right = same_direction_lanes(world_map.get_waypoint(t.location))
        if left >= 1 and right >= 1 and left + right >= 3:
            return t
    return points[0]


class Sim:
    def __init__(
        self,
        host: str = "localhost",
        port: int = 2000,
        map_name: str = "Town04_Opt",
        hz: int = 30,
        spawn: int | None = None,
        vehicle: str = "vehicle.tesla.model3",
        size: tuple[int, int] | None = (1280, 720),
    ) -> None:
        self.hz, self.size = hz, size
        self.client = carla.Client(host, port)
        self.client.set_timeout(120.0)
        world = self.client.get_world()
        if map_name not in world.get_map().name:
            print(f"loading {map_name} ...")
            world = self.client.load_world(map_name)
        self.world, self.map = world, world.get_map()
        self.original_settings = world.get_settings()
        self.original_weather = world.get_weather()
        if self.original_settings.synchronous_mode:  # left on by a session that crashed
            self.original_settings.synchronous_mode = False
            self.original_settings.fixed_delta_seconds = None
        if clear_leftovers(self.client, world):
            world.tick() if world.get_settings().synchronous_mode else world.wait_for_tick()
        s = world.get_settings()
        s.synchronous_mode, s.fixed_delta_seconds = True, 1.0 / hz
        world.apply_settings(s)
        self.extra_actors: list[carla.Actor] = []
        self.camera: carla.Sensor | None = None
        self.frames: queue.Queue[carla.Image] = queue.Queue()
        self.view = VIEWS[0]
        self.reversing = False  # in R the view becomes the rear camera (not in chase)
        self.frame = 0

        self.spawn = pick_spawn(self.map, spawn)
        bp = world.get_blueprint_library().find(vehicle)
        bp.set_attribute("role_name", "hero")
        try:
            self.car: carla.Vehicle = world.spawn_actor(bp, self.spawn)
            if size is not None:
                self.attach_camera()
            self.tick()  # car settles on the road; transforms become valid
        except BaseException:
            world.apply_settings(self.original_settings)  # never leave the server frozen
            raise

    @property
    def sim_time(self) -> float:
        return self.frame / self.hz

    @property
    def rear_view(self) -> bool:
        return self.reversing and self.view != "chase"  # chase sees behind the car anyway

    def attach_camera(self) -> None:
        if self.camera is not None:
            self.camera.stop()
            self.camera.destroy()
        assert self.size is not None
        bp = self.world.get_blueprint_library().find("sensor.camera.rgb")
        bp.set_attribute("image_size_x", str(self.size[0]))
        bp.set_attribute("image_size_y", str(self.size[1]))
        view = "rear" if self.rear_view else self.view
        bp.set_attribute("fov", str(FOV[view]))
        for name, value in CAMERA_LOOK.items():
            bp.set_attribute(name, value)
        if self.world.get_weather().sun_altitude_angle < 0:
            bp.set_attribute("exposure_compensation", NIGHT_EXPOSURE)
        self.camera = self.world.spawn_actor(bp, CAMERAS[view], attach_to=self.car)
        self.frames = queue.Queue()
        self.camera.listen(self.frames.put)

    def toggle_view(self) -> None:
        self.view = VIEWS[(VIEWS.index(self.view) + 1) % len(VIEWS)]
        if self.size is not None:
            self.attach_camera()

    def set_reversing(self, on: bool) -> None:
        if on == self.reversing:
            return
        self.reversing = on
        if self.size is not None and self.view != "chase":
            self.attach_camera()

    def reset_car(self) -> None:
        self.car.set_transform(self.spawn)
        self.car.set_target_velocity(carla.Vector3D())
        self.car.set_target_angular_velocity(carla.Vector3D())

    def speed_mps(self) -> float:
        v = self.car.get_velocity()
        return math.sqrt(v.x * v.x + v.y * v.y + v.z * v.z)

    def tick(self) -> np.ndarray | None:
        """Steps the world; returns the newest camera picture (BGRA), at most one tick old: CARLA
        draws this tick's picture while the car logic and the HUD run, instead of after them."""
        frame = self.world.tick()
        self.frame += 1
        if self.camera is None:
            return None
        try:
            while True:
                img = self.frames.get(timeout=2.0)
                if img.frame >= frame - 1 and self.frames.empty():
                    break
        except queue.Empty:
            return None
        return np.frombuffer(img.raw_data, dtype=np.uint8).reshape(img.height, img.width, 4)

    def close(self) -> None:
        if self.camera is not None:
            self.camera.stop()
        actors = [a for a in (self.camera, self.car, *self.extra_actors) if a is not None]
        for a in actors:
            if isinstance(a, carla.Sensor) and a.is_listening():
                a.stop()
        self.client.apply_batch_sync([carla.command.DestroyActor(a) for a in actors])
        self.world.set_weather(self.original_weather)
        self.world.apply_settings(self.original_settings)  # never leave the server frozen in sync


@dataclass(frozen=True, slots=True)
class StepOut:
    t: float
    speed_kmh: float
    applied: Controls  # what the car got this tick (driver's or the car's own)
    driver: Controls  # the driver's shaped input (shown on the HUD, used for takeover)
    reaction: Reaction
    pullover: PulloverCommand | None
    pi: PiState | None
    lane: LaneInfo
    frame: np.ndarray | None
    assisting: bool = False  # lane-keep assist steered this tick
    vehicle: VehicleReport | None = None  # latest driving-behaviour report
    new_vehicle_report: bool = False  # a fresh report was made this tick
    move: MoveCommand | None = None  # keep-right progress (CAPPED)


def log_row(out: StepOut) -> dict[str, Any]:
    pi, r, v = out.pi, out.reaction, out.vehicle
    row: dict[str, Any] = {
        "t": out.t,
        "mode": r.mode.value,
        "alert": pi.pattern if pi and pi.online else None,
        "emergency": int(pi.emergency) if pi and pi.online else None,
        "episode": pi.episode if pi and pi.online else None,
        "dms_online": int(bool(pi and pi.online)) if pi is not None else None,
        "eyes_open": None if pi is None or pi.eyes_open is None else int(pi.eyes_open),
        "speed_kmh": out.speed_kmh,
        "speed_cap_kmh": r.speed_cap_kmh,
        "driver_steer": out.driver.steer,
        "driver_throttle": out.driver.throttle,
        "driver_brake": out.driver.brake,
        "applied_steer": out.applied.steer,
        "applied_throttle": out.applied.throttle,
        "applied_brake": out.applied.brake,
        "assisting": int(out.assisting),
        "road_id": out.lane.wp.road_id,
        "lane_id": out.lane.wp.lane_id,
        "lanes_to_right": out.lane.lanes_to_right,
        "lane_offset_m": out.lane.offset_m,
        "heading_err_deg": out.lane.heading_err_deg,
        "pullover_phase": out.pullover.phase.value if out.pullover else None,
        "move_phase": out.move.phase.value if out.move else None,
        "hazards": int(r.hazards),
        "took_over": int(r.took_over),
    }
    if v is not None:
        row.update(
            {
                f"v_{k}": val
                for k, val in v.to_json().items()
                if k not in ("t", "valid_fraction", "baseline_done")
            }
        )
    return row


class Drive:
    def __init__(
        self,
        sim: Sim,
        bridge: PiBridge | None,
        clock: Callable[[], float] = time.monotonic,
        headlights: bool = False,
    ) -> None:
        self.sim, self.bridge, self.clock = sim, bridge, clock
        self.headlights = headlights
        self.shaper = InputShaper()
        self.machine = ReactionMachine()
        self.planner = PulloverPlanner()
        self.mover = RightLaneMover()
        self.auto = AutoDriver(sim.world, sim.car)
        self.lights = Lights(sim.car)
        self._mode = Mode.NORMAL
        self._wait_v = 0.0
        self._pull_done = False
        self.lane_keep = False  # the driver switched lane assist on
        self.assisting = False  # lane-keep assist steered this tick
        self.metrics = DrivingMetrics()
        self.log: SessionLog | None = None

    def reset(self) -> None:
        self.sim.reset_car()
        self.shaper.reset()
        self.machine = ReactionMachine()
        self._mode, self._pull_done = Mode.NORMAL, False

    def step(self, raw: RawInput, reverse: bool = False) -> StepOut:
        now = self.clock()
        dt = 1.0 / self.sim.hz
        self.assisting = False
        v = self.sim.speed_mps()
        pi = self.bridge.state() if self.bridge is not None else None
        lane = self.auto.lane()
        stick = deadzone(max(-1.0, min(1.0, raw.steer)), self.shaper.config.stick_deadzone)
        driver = self.shaper.update(raw, v * 3.6, dt)
        r = self.machine.update(now, pi, stick, self._pull_done)
        if self.lane_keep and r.mode is Mode.NORMAL:  # alerts switch it on by themselves
            r = replace(r, lane_assist=True)

        if r.mode is not self._mode:  # entering a mode
            if r.mode is Mode.PULLOVER:
                self.planner.start(now, v)
                self._pull_done = False
            elif r.mode is Mode.WAITING:
                self._wait_v = v
            elif r.mode is Mode.CAPPED:
                self.mover.start(now)
            self._mode = r.mode

        cmd: PulloverCommand | None = None
        move: MoveCommand | None = None
        right_blinker = False
        if r.mode is Mode.PULLOVER:
            cmd = self.planner.update(
                now,
                PulloverInputs(
                    speed_mps=v,
                    lanes_to_right=lane.lanes_to_right,
                    right_lane_clear=lane.lanes_to_right > 0 and self.auto.right_lane_clear(lane),
                    lane_width_m=lane.lane_width_m,
                    lateral_error_m=lane.offset_m - self.planner.edge_offset_m,
                ),
            )
            self._pull_done = cmd.done
            right_blinker = cmd.right_blinker
            ctrl = self.auto.drive(cmd.lane_shift, cmd.edge_offset_m, cmd.target_speed_mps, v)
        elif r.mode is Mode.WAITING:
            assert r.speed_cap_kmh is not None
            self._wait_v = ramp(
                self._wait_v, min(self._wait_v, r.speed_cap_kmh / 3.6), WAITING_DECEL * dt
            )
            ctrl = self.auto.drive(0, 0.0, self._wait_v, v)
        elif r.mode is Mode.STOPPED:
            ctrl = carla.VehicleControl(brake=1.0, hand_brake=True)
        else:
            throttle = driver.throttle
            if r.speed_cap_kmh is not None:  # never accelerate past the cap
                cap_throttle, cap_brake = self.auto_cap(v, r.speed_cap_kmh / 3.6)
                throttle = min(throttle, cap_throttle)
                driver_brake = max(driver.brake, cap_brake)
            else:
                driver_brake = driver.brake
            steer = driver.steer
            if r.keep_right:
                clear = lane.lanes_to_right > 0 and self.auto.right_lane_clear(lane)
                move = self.mover.update(now, lane.lanes_to_right, clear)
                right_blinker = move.right_blinker
            self.assisting = r.lane_assist and abs(stick) < LANE_ASSIST_HANDS_OFF and not reverse
            if self.assisting:  # hands off: the car holds the lane (or, in an alert, moves right)
                steer = self.auto.lane_steer(move.lane_shift if move else 0, 0.0, v)
                bend_throttle, bend_brake = self.auto_cap(
                    v, self.auto.curve_speed(lat_accel=LANE_ASSIST_BEND)
                )
                throttle = min(throttle, bend_throttle)
                driver_brake = max(driver_brake, bend_brake)
            ctrl = carla.VehicleControl(
                throttle=throttle, steer=steer, brake=driver_brake, reverse=reverse
            )
        self.sim.car.apply_control(ctrl)
        self.lights.set(r.hazards, right_blinker, self.headlights)
        frame = self.sim.tick()
        applied = Controls(steer=ctrl.steer, throttle=ctrl.throttle, brake=ctrl.brake)
        report = self.metrics.update(
            Sample(
                t=now,
                offset_m=lane.offset_m,
                lane_key=(lane.wp.road_id, lane.wp.lane_id),
                lane_width_m=lane.lane_width_m,
                steer=driver.steer,
                speed_kmh=v * 3.6,
                driver_steering=r.mode in (Mode.NORMAL, Mode.CAPPED) and not self.assisting,
                reverse=reverse,
            )
        )
        if report is not None and self.bridge is not None:
            self.bridge.send_vehicle(report.to_json())
        out = StepOut(
            now,
            v * 3.6,
            applied,
            driver,
            r,
            cmd,
            pi,
            lane,
            frame,
            self.assisting,
            self.metrics.report,
            report is not None,
            move,
        )
        if self.log is not None:
            self.log.row(log_row(out))
        return out

    def start_log(self, directory: Path, meta: dict[str, Any]) -> SessionLog:
        self.stop_log()
        self.log = SessionLog(
            directory,
            {
                **meta,
                "hz": self.sim.hz,
                "map": self.sim.map.name,
                "input_shaping": asdict(self.shaper.config),
                "metrics": asdict(self.metrics.config),
            },
        )
        return self.log

    def stop_log(self) -> None:
        if self.log is not None:
            self.log.close()
            self.log = None

    @staticmethod
    def auto_cap(v: float, cap: float) -> tuple[float, float]:
        """(max throttle, minimum brake) that hold the car at or below the cap."""
        if v > cap + 1.5:
            return 0.0, min(0.4, 0.08 * (v - cap))
        if v > cap - 1.0:
            return cap / 45.0, 0.0  # enough throttle to hold the cap, not to pass it
        return 1.0, 0.0
