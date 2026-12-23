---
title: Module - drive
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/drive.py
tests: []
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/drive.py
---

# Module - drive

Back to [[CARLA Simulator Docs]] · the tick as a diagram: [[Sim Architecture]]

> [!warning] Uncommitted
> The working tree adds the `RightLaneMover` wiring (`drive.py:287`, `:323-324`, `:361-367`), the
> `StepOut.move` field (`:187`), the `move_phase` log column (`:215`) and the `DASHCAMS` mounts for
> the replayed road clips (`:41-52`).

## Job

One simulation tick:
1. read the DMS;
2. decide what the car does;
3. drive;
4. step CARLA.

`Sim` owns the CARLA world: sync mode, the car and the camera. `Drive.step()` is shared by the
interactive app and the headless runner. Time comes from an injected clock, so the runner can use
simulation time, which is repeatable and faster than real time (`sim/src/rtdms_sim/drive.py:1-6`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `VIEWS`, `CAMERAS`, `FOV` | `drive.py:37-45` | driver views: `bonnet` (default, at the windscreen, FOV 90), `chase` (FOV 90), `cockpit` (FOV 100), and `rear` for reversing (FOV 110); uncommitted (22 Dec) |
| `CAMERA_LOOK`, `NIGHT_EXPOSURE` | `drive.py:46-52` | picture settings: less motion blur, −0.55 stops by day, +0.8 at night, more contrast, slightly warmer; uncommitted (22 Dec) |
| `ground_px(back_m, right_m, size)` | `drive.py:70-84` | where a point on the ground lands in the rear view |
| `Sim.set_reversing(on)` | `drive.py:173-178` | switches to and from the rear camera |
| `DASHCAMS` | `drive.py:53-64` | road dash cams for the replay: `front` 1280×720 FOV 120, `rear` 960×540 FOV 120 |
| `WAITING_DECEL` | `drive.py:65` | 1.0 m/s² easing to the WAITING speed |
| `LANE_ASSIST_HANDS_OFF` | `drive.py:66` | 0.15: below this the hands are off |
| `LANE_ASSIST_BEND` | `drive.py:67` | 5.0 m/s²: while the assist steers, the car slows for bends sharper than this |
| `Drive.lane_keep` | `drive.py:293` | the driver's lane assist switch ([[Sim Controls#Lane assist]]) |
| `pick_spawn(map, index)` | `drive.py:83-91` | the given index, or the first inner lane of a 4-lane carriageway (Town04 highway) |
| `Sim` | `drive.py:94-214` | client (120 s timeout), loads the map, sync mode at `1/hz`, clears leftovers, spawns the hero (`role_name` `hero`), attaches the view camera |
| `Sim.tick()` | `drive.py:189-203` | `world.tick()`, then returns the newest camera picture (BGRA), at most one tick old. CARLA draws this tick's picture while the car logic and HUD run, which makes a frame about 10 % shorter (22 Dec: median 26.7 to 23.8 ms without the 30 fps cap; the camera is drawn by `app.draw_camera`). Waits up to 2 s if there is none |
| `Sim.close()` | `drive.py:205-214` | destroys actors and restores the original settings and weather |
| `StepOut` | `drive.py:218-231` | `t`, `speed_kmh`, `applied`, `driver`, `reaction`, `pullover`, `pi`, `lane`, `frame`, `assisting`, `vehicle`, `new_vehicle_report`, `move` |
| `log_row(out)` | `drive.py:234-271` | one CSV row ([[Module - log]]) |
| `Drive` | `drive.py:274-439` | holds shaper, machine, planner, mover, auto-driver, lights, metrics, log |
| `Drive.step(raw, reverse)` | `drive.py:304-412` | the tick |
| `Drive.start_log` / `stop_log` | `drive.py:413-430` | session log with the input shaping and metrics config in the header |
| `Drive.auto_cap(v, cap)` | `drive.py:433-439` | (max throttle, min brake) that hold the car at or below the cap |

## `step()` per mode

| Mode | Control | Line |
|---|---|---|
| PULLOVER | `PulloverPlanner.update()` → `AutoDriver.drive()` | `drive.py:330-343` |
| WAITING | ramp to `min(speed, 50 km/h)` at 1 m/s² → `AutoDriver.drive(0, 0, v)` | `drive.py:344-349` |
| STOPPED | `VehicleControl(brake=1.0, hand_brake=True)` | `drive.py:350-351` |
| NORMAL / CAPPED | your controls; under a cap `throttle = min(throttle, cap)` and `brake = max(brake, cap brake)`; keep right if `r.keep_right`; lane assist if `lane_assist` and hands off and not reversing | `drive.py:352-375` |

On entering a mode: PULLOVER starts the planner, WAITING stores the speed, CAPPED starts the mover
(`drive.py:317-325`).

## Inputs and outputs

- **In:** `RawInput` and the `reverse` flag from [[Module - app]] or [[Module - runner]];
  `PiBridge.state()`.
- **Out:**
  - `StepOut`;
  - car control and lights;
  - a `VehicleReport` to the bridge once a second;
  - a log row when logging.

## Tests

No unit tests: `Drive` and `Sim` need a CARLA server. The pure parts it calls are tested
([[Module - reactions]], [[Module - pullover]], [[Module - controller]], [[Module - driving_metrics]]).
The whole tick is exercised by the headless runner ([[Sim Testing]]).
