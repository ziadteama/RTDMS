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
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/drive.py
---

# Module - drive

Back to [[CARLA Simulator Docs]] · the tick as a diagram: [[Sim Architecture]]

> [!warning] Uncommitted
> The working tree adds the `RightLaneMover` wiring (`drive.py:243`, `:276-277`, `:314-320`), the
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
| `CAMERAS` | `drive.py:37-40` | driver views: `cockpit` (x 0.15, y −0.36, z 1.25, pitch −4, FOV 100) and `chase` (x −6.5, z 2.6, pitch −12, FOV 90) |
| `DASHCAMS` | `drive.py:41-52` | road dash cams for the replay: `front` 1280×720 FOV 120, `rear` 960×540 FOV 120 |
| `WAITING_DECEL` | `drive.py:53` | 1.0 m/s² easing to the WAITING speed |
| `LANE_ASSIST_HANDS_OFF` | `drive.py:54` | 0.15: below this the hands are off |
| `pick_spawn(map, index)` | `drive.py:57-65` | the given index, or the first inner lane of a 4-lane carriageway (Town04 highway) |
| `Sim` | `drive.py:68-170` | client (120 s timeout), loads the map, sync mode at `1/hz`, clears leftovers, spawns the hero (`role_name` `hero`), attaches the view camera |
| `Sim.tick()` | `drive.py:146-159` | `world.tick()`, then waits up to 2 s for the camera frame; returns RGB |
| `Sim.close()` | `drive.py:161-170` | destroys actors and restores the original settings and weather |
| `StepOut` | `drive.py:174-187` | `t`, `speed_kmh`, `applied`, `driver`, `reaction`, `pullover`, `pi`, `lane`, `frame`, `assisting`, `vehicle`, `new_vehicle_report`, `move` |
| `log_row(out)` | `drive.py:190-227` | one CSV row ([[Module - log]]) |
| `Drive` | `drive.py:230-387` | holds shaper, machine, planner, mover, auto-driver, lights, metrics, log |
| `Drive.step(raw, reverse)` | `drive.py:259-360` | the tick |
| `Drive.start_log` / `stop_log` | `drive.py:361-378` | session log with the input shaping and metrics config in the header |
| `Drive.auto_cap(v, cap)` | `drive.py:381-387` | (max throttle, min brake) that hold the car at or below the cap |

## `step()` per mode

| Mode | Control | Line |
|---|---|---|
| PULLOVER | `PulloverPlanner.update()` → `AutoDriver.drive()` | `drive.py:283-296` |
| WAITING | ramp to `min(speed, 50 km/h)` at 1 m/s² → `AutoDriver.drive(0, 0, v)` | `drive.py:297-302` |
| STOPPED | `VehicleControl(brake=1.0, hand_brake=True)` | `drive.py:303-304` |
| NORMAL / CAPPED | your controls; under a cap `throttle = min(throttle, cap)` and `brake = max(brake, cap brake)`; keep right if `r.keep_right`; lane assist if `lane_assist` and hands off and not reversing | `drive.py:305-323` |

On entering a mode: PULLOVER starts the planner, WAITING stores the speed, CAPPED starts the mover
(`drive.py:270-278`).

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
