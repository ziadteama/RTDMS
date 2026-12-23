---
title: Module - autodrive
tags:
  - sim
  - carla
  - module
status: current
committed: true
module: sim/src/rtdms_sim/autodrive.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/autodrive.py
---

# Module - autodrive

Back to [[CARLA Simulator Docs]] · control laws: [[Module - pullover]]

## Job

The CARLA side of the car's own driving: lane geometry, the right-lane check, steering and speed
(`sim/src/rtdms_sim/autodrive.py:1`). It also sets the car's lights.

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `same_direction_lanes(wp)` | `autodrive.py:13-26` | (driving lanes to the left, to the right) going the same way |
| `LaneInfo` | `autodrive.py:29-35` | `wp`, `lanes_to_right`, `lanes_to_left`, `offset_m` (+ = right), `heading_err_deg`, `lane_width_m` |
| `AutoDriver.__init__` | `autodrive.py:43-54` | wheelbase from wheel positions (cm → m, ≥ 2 m), max steer angle (fallback 70°), CARLA's speed steering curve |
| `steer_multiplier(speed)` | `autodrive.py:56-63` | CARLA scales steering down with speed; commands are divided by it |
| `curve_speed(preview_m=120, lat_accel=3.0)` | `autodrive.py:65-81` | highest speed for the tightest bend ahead |
| `waypoint()` | `autodrive.py:83-104` | the car's lane, robust to junctions (keeps following the lane it was in) |
| `lane()` | `autodrive.py:106-119` | `LaneInfo` now |
| `_in_lane(...)` | `autodrive.py:122-137` | is another car in a given lane at a given distance along it |
| `lead_vehicle(ahead_m=70, half_lane_m=1.6)` | `autodrive.py:139-158` | (gap, speed) of the nearest car ahead in this lane; gap is bumper to bumper (−4.5 m) |
| `follow_speed(target, speed)` | `autodrive.py:160-167` | keep a 2 s gap + 5 m standstill |
| `right_lane_clear(lane, behind_m=20, ahead_m=25)` | `autodrive.py:169-187` | false if no right lane, inside a junction, or a car in the right lane (±1.9 m) |
| `lane_steer(lane_shift, edge_offset_m, speed)` | `autodrive.py:189-227` | Stanley at the front axle + curvature feed-forward over ~0.3 s of road; `lane_shift=1` tracks the right lane |
| slip correction in `lane_steer` | `autodrive.py:217-219` | above about 78 km/h: adds steering for the nose-in angle of a fast bend; fitted on Town04 with the Model 3, so check it again for another car |
| `drive(lane_shift, edge, target, speed)` | `autodrive.py:233-244` | `VehicleControl`: `lane_steer` + `speed_command(follow_speed(min(target, curve_speed)))`; hand brake when stopped |
| `Lights.set(hazards, right_blinker, headlights)` | `autodrive.py:247-264` | sets lamps only when they change; hazards = both blinkers |

## Inputs and outputs

- **In:** the CARLA world and the hero car. Commands from [[Module - pullover]] (`lane_shift`,
  `edge_offset_m`, `target_speed_mps`).
- **Out:**
  - `carla.VehicleControl`;
  - `LaneInfo` for [[Module - drive]], [[Module - driving_metrics]] and [[Module - log]];
  - the lights.

## Constants

| Value | Meaning | Line |
|---|---|---|
| 3.0 m/s² | max sideways acceleration in bends | `autodrive.py:65` |
| 120 m, 10 m steps | curve preview | `autodrive.py:65-68` |
| 2 s + 5 m | following gap | `autodrive.py:166` |
| 20 m behind, 25 m ahead, ±1.9 m | right-lane gap check | `autodrive.py:170`, `:185` |
| 70 m, ±1.6 m | lead-car search | `autodrive.py:140` |
| `max(4.0, 0.3·v)` m | curvature span for the feed-forward | `autodrive.py:210` |

> [!note] Junctions
> Inside a junction, CARLA may snap the car to an overlapping ramp connector. `waypoint()` keeps
> following the previous lane there (`autodrive.py:83-104`). No lane change is allowed inside a
> junction (`autodrive.py:172-174`).

## Tests

No unit tests: the module needs a CARLA server. It is exercised by the headless runner
([[Sim Testing]]).
