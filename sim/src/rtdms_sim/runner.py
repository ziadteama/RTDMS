"""Headless scenario runner: a scripted driver, the fake Pi (real fusion code), CARLA, no window.

Runs on simulation time, so results are repeatable and faster than real time. The scripted
driver keeps its lane at the cruise speed while "awake"; when the scenario shuts its eyes it lets
go of the stick (the car drifts, as a sleeping driver's would); when the eyes reopen it takes
over with a deliberate steer. Writes one JSON result per run.

  python -m rtdms_sim.runner --scenario unresponsive
  python -m rtdms_sim.runner --all --out results/
"""

from __future__ import annotations

import argparse
import json
import math
import time
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import carla

from .bridge import PiBridge
from .autodrive import same_direction_lanes
from .controller import RawInput, stick_for
from .drive import Drive, Sim, StepOut
from .fake_pi import SCENARIOS, FakePi
from .pullover import speed_command
from .reactions import CAR_IN_CONTROL, Mode

RUNNER_SCENARIOS = {  # scenario → seconds to simulate
    "unresponsive": 75.0,
    "unresponsive_watch": 65.0,
    "slump": 75.0,
    "recover": 45.0,
    "drowsy": 50.0,
    "phone": 60.0,
    "distracted": 30.0,
}


class ScriptedDriver:
    """Lane-keeping 'human' whose hands follow the fake Pi's virtual driver state."""

    def __init__(self, drive: Drive, cruise_kmh: float) -> None:
        self.drive, self.cruise = drive, cruise_kmh / 3.6
        self.last_throttle = 0.0

    def input(self, awake: bool) -> RawInput:
        v = self.drive.sim.speed_mps()
        if not awake:  # hands slack on the stick, foot stays where it was on the pedal
            return RawInput(steer=0.0, throttle=self.last_throttle, brake=0.0)
        stick = stick_for(self.drive.auto.lane_steer(0, 0.0, v), v * 3.6,
                          self.drive.shaper.config)  # undo the pad shaping
        if self.drive.machine.mode in CAR_IN_CONTROL:
            # awake again while the car drives: a firm, deliberate steer until it hands back
            stick = 0.45 if stick >= 0 else -0.45  # 0.3 after the 8 % deadzone = takeover
        throttle, brake = speed_command(v, min(self.cruise, self.drive.auto.curve_speed()))
        self.last_throttle = throttle
        return RawInput(steer=stick, throttle=throttle, brake=brake)


@dataclass
class Result:
    scenario: str
    seed_spawn: int | None
    events: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def run(scenario: str, seconds: float, sim: Sim, cruise_kmh: float = 100.0,
        traffic: Any = None) -> Result:
    fake = FakePi(SCENARIOS[scenario], clock=lambda: sim.sim_time)
    bridge = PiBridge("alert", "camera",
                      fetch=lambda u: fake.snapshot()[0] if u == "alert" else fake.snapshot()[1],
                      clock=lambda: sim.sim_time)
    drive = Drive(sim, bridge, clock=lambda: sim.sim_time)
    driver = ScriptedDriver(drive, cruise_kmh)
    col = sim.world.spawn_actor(sim.world.get_blueprint_library().find("sensor.other.collision"),
                                carla.Transform(), attach_to=sim.car)
    hits: list[str] = []
    col.listen(lambda e: hits.append(e.other_actor.type_id))
    res = Result(scenario, None)
    dt = 1.0 / sim.hz
    last: tuple[Any, ...] = ()
    alert_onset: dict[str, float] = {}
    mode_onset: dict[str, float] = {}
    phase_onset: dict[str, float] = {}
    max_abs_offset = 0.0
    start_loc = sim.car.get_location()
    pull_start_loc: carla.Location | None = None
    out: StepOut | None = None
    try:
        # warm-up: get to cruise speed before the scenario clock matters
        while sim.speed_mps() < cruise_kmh / 3.6 - 3 and sim.sim_time < 20:
            sim.car.apply_control(carla.VehicleControl(
                throttle=speed_command(sim.speed_mps(), cruise_kmh / 3.6)[0],
                steer=_lane_steer(drive)))
            sim.tick()
        fake.t0 = sim.sim_time
        fake.monitor.reset()
        t_start = sim.sim_time
        while sim.sim_time - t_start < seconds:
            fake.step()
            bridge.poll_once()
            d = fake.snapshot()[2]
            awake = d["face"] and not d["eyes_closed"]
            out = drive.step(driver.input(awake))
            t = round(sim.sim_time - t_start, 2)
            pi = out.pi
            key = (pi.pattern if pi else None, pi.emergency if pi else None, out.reaction.mode,
                   out.pullover.phase if out.pullover else None)
            if key != last:
                ev = {"t": t, "alert": key[0], "emergency": key[1], "mode": key[2].value,
                      "phase": key[3].value if key[3] else None,
                      "speed_kmh": round(out.speed_kmh, 1), "lanes_to_right": out.lane.lanes_to_right}
                res.events.append(ev)
                last = key
                alert_onset.setdefault(f"{key[0]}{'+emergency' if key[1] else ''}", t)
                mode_onset.setdefault(key[2].value, t)
                if key[3]:
                    phase_onset.setdefault(key[3].value, t)
                if key[2] is Mode.PULLOVER and pull_start_loc is None:
                    pull_start_loc = sim.car.get_location()
            if out.reaction.mode is Mode.NORMAL and awake:
                max_abs_offset = max(max_abs_offset, abs(out.lane.offset_m))
            if out.reaction.mode is Mode.STOPPED and sim.speed_mps() < 0.1 and \
                    "stopped_still" not in mode_onset:
                mode_onset["stopped_still"] = t
    finally:
        col.stop()
        col.destroy()
    assert out is not None
    lane = drive.auto.lane()
    res.summary = {
        "alert_onset_s": alert_onset,
        "mode_onset_s": mode_onset,
        "pullover_phase_onset_s": phase_onset,
        "final_mode": out.reaction.mode.value,
        "final_speed_kmh": round(sim.speed_mps() * 3.6, 2),
        "final_lanes_to_right": lane.lanes_to_right,
        "final_offset_from_lane_centre_m": round(lane.offset_m, 2),
        "final_lane_width_m": round(lane.lane_width_m, 2),
        "pullover_distance_m": round(sim.car.get_location().distance(pull_start_loc), 1)
        if pull_start_loc else None,
        "distance_m": round(sim.car.get_location().distance(start_loc), 1),
        "collisions": sorted(set(hits)),
        "max_abs_lane_offset_awake_m": round(max_abs_offset, 2),
        "time_emergency_to_stopped_s": round(mode_onset["stopped_still"]
                                             - alert_onset["max+emergency"], 1)
        if "stopped_still" in mode_onset and "max+emergency" in alert_onset else None,
    }
    return res


def straightest_spawn(world_map: carla.Map, ahead_m: float = 1500.0) -> int:
    """Index of the highway spawn point (inner lane, 4 lanes) with the least heading change over
    the next `ahead_m`: a driver who lets go of the stick drifts slowly instead of hitting a
    curve, so scenarios measure the DMS and the car, not the bend."""
    best, best_turn = 0, math.inf
    for i, t in enumerate(world_map.get_spawn_points()):
        wp = world_map.get_waypoint(t.location)
        left, right = same_direction_lanes(wp)
        if left < 1 or right < 1 or left + right < 3:
            continue
        turn, cur, yaw = 0.0, wp, wp.transform.rotation.yaw
        for _ in range(int(ahead_m / 10)):
            nxt = cur.next(10.0)
            if not nxt:
                turn = math.inf
                break
            cur = nxt[0]
            turn += abs((cur.transform.rotation.yaw - yaw + 180) % 360 - 180)
            yaw = cur.transform.rotation.yaw
        if turn < best_turn:
            best, best_turn = i, turn
    return best


def _lane_steer(drive: Drive) -> float:
    return drive.auto.lane_steer(0, 0.0, drive.sim.speed_mps())


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("--scenario", choices=sorted(RUNNER_SCENARIOS), default="unresponsive")
    p.add_argument("--all", action="store_true")
    p.add_argument("--spawn", type=int)
    p.add_argument("--cruise-kmh", type=float, default=100.0)
    p.add_argument("--map", default="Town04_Opt")
    p.add_argument("--out", type=Path)
    a = p.parse_args(argv)
    names = sorted(RUNNER_SCENARIOS) if a.all else [a.scenario]
    spawn = a.spawn
    for name in names:
        sim = Sim(map_name=a.map, spawn=spawn, size=None)
        if spawn is None:  # first run: find the straight stretch, then respawn there
            spawn = straightest_spawn(sim.map)
            sim.close()
            sim = Sim(map_name=a.map, spawn=spawn, size=None)
        wall = time.monotonic()
        try:
            res = run(name, RUNNER_SCENARIOS[name], sim, a.cruise_kmh)
        finally:
            sim.close()
        res.seed_spawn = spawn
        print(f"== {name} ({time.monotonic() - wall:.0f} s wall)")
        for ev in res.events:
            print("  ", ev)
        print("  summary:", json.dumps(res.summary, indent=None))
        if a.out:
            a.out.mkdir(parents=True, exist_ok=True)
            (a.out / f"{name}.json").write_text(json.dumps(res.__dict__, indent=2), "utf-8")


if __name__ == "__main__":
    main()
