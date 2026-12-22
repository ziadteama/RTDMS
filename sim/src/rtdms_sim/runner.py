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

from .autodrive import same_direction_lanes
from .bridge import PiBridge
from .controller import RawInput, stick_for
from .drive import Drive, Sim, StepOut
from .fake_pi import SCENARIOS, FakePi
from .pullover import speed_command
from .reactions import CAR_IN_CONTROL, Mode
from .world_extras import (
    geolocation,
    release_traffic,
    set_weather,
    spawn_alongside,
    spawn_traffic,
)


@dataclass(frozen=True)
class Spec:
    fake_pi: str  # fake_pi.SCENARIOS timeline (what the camera / watch report)
    seconds: float
    weave_from_s: float | None = None  # the driver's own driving turns drowsy from here
    traffic: int = 0  # autopilot cars around the hero (Traffic Manager)
    weather: str | None = None  # CARLA weather preset, e.g. ClearNight
    alongside_at_s: float | None = None  # put cars in the lanes to the right at this time


RUNNER_SCENARIOS = {
    "unresponsive": Spec("unresponsive", 75.0),
    "unresponsive_watch": Spec("unresponsive_watch", 65.0),
    "slump": Spec("slump", 75.0),
    "recover": Spec("recover", 45.0),
    "drowsy": Spec("drowsy", 50.0),
    "phone": Spec("phone", 60.0),
    "eating": Spec("eating", 45.0),
    "distracted": Spec("distracted", 30.0),
    # driving behaviour (Phase 3/4): 200 s of alert driving builds the driver's baseline first
    "baseline": Spec("none", 300.0),
    "weaving": Spec("none", 300.0, weave_from_s=200.0),
    "weaving_drowsy_eyes": Spec("late_drowsy", 300.0, weave_from_s=200.0),
    # Phase 6: the pull-over among traffic (must wait for a clear right lane), and at night
    # cars appear on the right just as the pull-over starts (max at 18 s), so it must wait for gaps
    "unresponsive_traffic": Spec("unresponsive", 100.0, traffic=60, alongside_at_s=18.1),
    "unresponsive_night_rain": Spec("unresponsive", 75.0, weather="HardRainNight"),
}
LAPSE_CYCLE_S, LAPSE_S = 6.0, 3.0  # drowsy driving: 3 s hands slack, then a sharp correction


class ScriptedDriver:
    """Lane-keeping 'human' whose hands follow the fake Pi's virtual driver state. With
    `weaving` on it drives like a drowsy driver: lapses with the hands slack (the car drifts
    toward a line), then a sharp over-correction."""

    def __init__(self, drive: Drive, cruise_kmh: float) -> None:
        self.drive, self.cruise = drive, cruise_kmh / 3.6
        self.last_throttle = 0.0
        self.weaving = False

    def input(self, awake: bool, t: float = 0.0) -> RawInput:
        v = self.drive.sim.speed_mps()
        if not awake:  # hands slack on the stick, foot stays where it was on the pedal
            return RawInput(steer=0.0, throttle=self.last_throttle, brake=0.0)
        steer = self.drive.auto.lane_steer(0, 0.0, v)
        if self.drive.machine.mode is Mode.CAPPED:  # lets the assist keep right (hands off)
            steer = 0.0
        if self.weaving and self.drive.machine.mode not in CAR_IN_CONTROL:
            cycle = int(t // LAPSE_CYCLE_S)
            if t % LAPSE_CYCLE_S < LAPSE_S:  # lapse: slack hands with a slight pull to one side
                steer = 0.002 if cycle % 2 else -0.002
            else:  # waking jolt: over-correct back toward the centre
                steer *= 1.8
        stick = stick_for(steer, v * 3.6, self.drive.shaper.config)  # undo the pad shaping
        if self.drive.machine.mode in CAR_IN_CONTROL:
            # awake again while the car drives: a firm, deliberate steer until it hands back
            stick = 0.45 if stick >= 0 else -0.45  # 0.3 after the 8 % deadzone = takeover
        auto = self.drive.auto
        throttle, brake = speed_command(
            v, auto.follow_speed(min(self.cruise, auto.curve_speed()), v)
        )
        self.last_throttle = throttle
        return RawInput(steer=stick, throttle=throttle, brake=brake)


@dataclass
class Result:
    scenario: str
    seed_spawn: int | None
    events: list[dict[str, Any]] = field(default_factory=list)
    summary: dict[str, Any] = field(default_factory=dict)


def run(scenario: str, sim: Sim, cruise_kmh: float = 100.0, log_dir: Path | None = None) -> Result:
    spec = RUNNER_SCENARIOS[scenario]
    seconds = spec.seconds
    fake = FakePi(SCENARIOS[spec.fake_pi], clock=lambda: sim.sim_time)
    bridge = PiBridge(
        "alert",
        "camera",
        fetch=lambda u: fake.snapshot()[0] if u == "alert" else fake.snapshot()[1],
        clock=lambda: sim.sim_time,
        vehicle_url="vehicle",
        send=lambda _url, report: fake.set_vehicle(report),
    )
    night = set_weather(sim.world, spec.weather) if spec.weather else False
    drive = Drive(sim, bridge, clock=lambda: sim.sim_time, headlights=night)
    driver = ScriptedDriver(drive, cruise_kmh)
    if spec.traffic:
        sim.extra_actors += spawn_traffic(sim.client, sim.world, sim.spawn.location, spec.traffic)
    if log_dir is not None:
        drive.start_log(
            log_dir, {"scenario": scenario, "runner": True, "weave_from_s": spec.weave_from_s}
        )
    reports: dict[str, list[dict[str, Any]]] = {"before_weave": [], "after_weave": []}
    col = sim.world.spawn_actor(
        sim.world.get_blueprint_library().find("sensor.other.collision"),
        carla.Transform(),
        attach_to=sim.car,
    )
    hits: list[str] = []
    col.listen(lambda e: hits.append(e.other_actor.type_id))
    res = Result(scenario, None)
    dt = 1.0 / sim.hz
    last: tuple[Any, ...] = ()
    alert_onset: dict[str, float] = {}
    mode_onset: dict[str, float] = {}
    phase_onset: dict[str, float] = {}
    move_onset: dict[str, float] = {}
    max_abs_offset = 0.0
    blocked_s = 0.0
    alongside_done = False
    start_loc = sim.car.get_location()
    pull_start_loc: carla.Location | None = None
    out: StepOut | None = None
    try:
        # warm-up: get to cruise speed before the scenario clock matters
        while sim.speed_mps() < cruise_kmh / 3.6 - 3 and sim.sim_time < 20:
            v = sim.speed_mps()
            throttle, brake = speed_command(v, drive.auto.follow_speed(cruise_kmh / 3.6, v))
            sim.car.apply_control(
                carla.VehicleControl(throttle=throttle, brake=brake, steer=_lane_steer(drive))
            )
            sim.tick()
        fake.t0 = sim.sim_time
        fake.monitor.reset()
        t_start = sim.sim_time
        while sim.sim_time - t_start < seconds:
            fake.step()
            bridge.poll_once()
            d = fake.snapshot()[2]
            awake = d["face"] and not d["eyes_closed"]
            t = round(sim.sim_time - t_start, 2)
            if spec.alongside_at_s is not None and not alongside_done and t >= spec.alongside_at_s:
                alongside_done = True
                cars = spawn_alongside(
                    sim.client,
                    sim.world,
                    drive.auto.waypoint(),
                    speed_kmh=max(20.0, sim.speed_mps() * 3.6),
                )
                sim.extra_actors += cars
                res.events.append({"t": t, "traffic_alongside": len(cars)})
            driver.weaving = spec.weave_from_s is not None and t >= spec.weave_from_s
            out = drive.step(driver.input(awake, t))
            if out.new_vehicle_report and out.vehicle is not None:
                key_w = "after_weave" if driver.weaving else "before_weave"
                reports[key_w].append({**out.vehicle.to_json(), "t": t})
            pi = out.pi
            key = (
                pi.pattern if pi else None,
                pi.emergency if pi else None,
                out.reaction.mode,
                out.pullover.phase if out.pullover else None,
                out.move.phase if out.move else None,
            )
            if key != last:
                ev = {
                    "t": t,
                    "alert": key[0],
                    "emergency": key[1],
                    "mode": key[2].value,
                    "phase": key[3].value if key[3] else None,
                    "keep_right": key[4].value if key[4] else None,
                    "speed_kmh": round(out.speed_kmh, 1),
                    "lanes_to_right": out.lane.lanes_to_right,
                }
                res.events.append(ev)
                last = key
                alert_onset.setdefault(f"{key[0]}{'+emergency' if key[1] else ''}", t)
                mode_onset.setdefault(key[2].value, t)
                if key[3]:
                    phase_onset.setdefault(key[3].value, t)
                if key[4]:
                    move_onset.setdefault(key[4].value, t)
                if key[2] is Mode.PULLOVER and pull_start_loc is None:
                    pull_start_loc = sim.car.get_location()
            if out.reaction.mode is Mode.NORMAL and awake:
                max_abs_offset = max(max_abs_offset, abs(out.lane.offset_m))
            if (
                out.pullover is not None
                and out.pullover.phase.value == "changing lane"
                and out.pullover.lane_shift == 0
                and out.lane.lanes_to_right > 0
                and not drive.auto.right_lane_clear(out.lane)
            ):
                blocked_s += dt  # waiting for a gap in the right lane
            if (
                out.reaction.mode is Mode.STOPPED
                and sim.speed_mps() < 0.1
                and "stopped_still" not in mode_onset
            ):
                mode_onset["stopped_still"] = t
    finally:
        col.stop()
        col.destroy()
        drive.stop_log()
        if spec.traffic or spec.alongside_at_s is not None:
            release_traffic(sim.client)
    assert out is not None
    lane = drive.auto.lane()
    res.summary = {
        "alert_onset_s": alert_onset,
        "mode_onset_s": mode_onset,
        "pullover_phase_onset_s": phase_onset,
        "keep_right_onset_s": move_onset,
        "final_mode": out.reaction.mode.value,
        "final_speed_kmh": round(sim.speed_mps() * 3.6, 2),
        "final_lanes_to_right": lane.lanes_to_right,
        "final_offset_from_lane_centre_m": round(lane.offset_m, 2),
        "final_lane_width_m": round(lane.lane_width_m, 2),
        "pullover_distance_m": round(sim.car.get_location().distance(pull_start_loc), 1)
        if pull_start_loc
        else None,
        "distance_m": round(sim.car.get_location().distance(start_loc), 1),
        "collisions": sorted(set(hits)),
        "max_abs_lane_offset_awake_m": round(max_abs_offset, 2),
        "time_unresponsive_to_stopped_s": round(mode_onset["stopped_still"] - alert_onset["max"], 1)
        if "stopped_still" in mode_onset and "max" in alert_onset
        else None,
        "time_emergency_to_stopped_s": round(
            mode_onset["stopped_still"] - alert_onset["max+emergency"], 1
        )
        if "stopped_still" in mode_onset and "max+emergency" in alert_onset
        else None,
        "vehicle": {k: summarise_reports(v) for k, v in reports.items() if v},
        "stop_geo": geolocation(sim.map, sim.car.get_location())
        if out.reaction.mode is Mode.STOPPED
        else None,
        "traffic": spec.traffic,
        "weather": spec.weather,
        "right_lane_blocked_s": round(blocked_s, 1),
    }
    return res


def summarise_reports(reports: list[dict[str, Any]]) -> dict[str, Any]:
    """Peak driving-behaviour scores over the good-quality reports of one part of a run."""
    good = [r for r in reports if r["quality"] == "good"]
    out: dict[str, Any] = {
        "reports": len(reports),
        "good": len(good),
        "qualities": sorted({r["quality"] for r in reports}),
    }
    for k in (
        "sdlp_m",
        "sdlp_ratio",
        "reversals_per_min",
        "reversal_ratio",
        "line_crossings_per_min",
    ):
        vals = [r[k] for r in good if r.get(k) is not None]
        out[f"max_{k}"] = round(max(vals), 3) if vals else None
    tlc = [r["min_tlc_s"] for r in good if r.get("min_tlc_s") is not None]
    out["min_tlc_s"] = round(min(tlc), 2) if tlc else None
    return out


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
    p.add_argument("--out", type=Path, help="write one JSON result per scenario here")
    p.add_argument("--log", type=Path, help="also write each run's per-tick session CSV here")
    p.add_argument("--quiet", action="store_true", help="summary only, no event list")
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
            res = run(name, sim, a.cruise_kmh, a.log)
        finally:
            sim.close()
        res.seed_spawn = spawn
        print(f"== {name} ({time.monotonic() - wall:.0f} s wall)")
        for ev in [] if a.quiet else res.events:
            print("  ", ev)
        print("  summary:", json.dumps(res.summary, indent=None))
        if a.out:
            a.out.mkdir(parents=True, exist_ok=True)
            (a.out / f"{name}.json").write_text(json.dumps(res.__dict__, indent=2), "utf-8")


if __name__ == "__main__":
    main()
