---
title: Module - pullover
tags:
  - sim
  - carla
  - module
  - safety
status: current
committed: false
module: sim/src/rtdms_sim/pullover.py
tests:
  - sim/tests/test_pullover.py
  - sim/tests/test_lane_mover.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/pullover.py
  - sim/tests/test_pullover.py
  - sim/tests/test_lane_mover.py
---

# Module - pullover

Back to [[CARLA Simulator Docs]] · thresholds: [[Sim Car Reactions and Escalation]]

> [!warning] Uncommitted
> `MovePhase`, `MoveCommand` and `RightLaneMover` (`pullover.py:151-217`) and
> `sim/tests/test_lane_mover.py` are new in the working tree (16 Dec).

## Job

The minimal-risk manoeuvre: signal, change lanes right until the rightmost driving lane, move to its
right edge, brake to a stop. User decision 2 is to stop in the rightmost lane, not on the shoulder.
The module is pure planning and control maths. [[Module - autodrive]] measures the world and applies
the commands (`sim/src/rtdms_sim/pullover.py:1-5`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `Phase` | `pullover.py:14-19` | `SIGNAL "signalling"`, `CHANGE_LANE "changing lane"`, `EDGE "moving to lane edge"`, `BRAKE "braking"`, `DONE "stopped"` |
| `PulloverConfig` | `pullover.py:23-36` | timings, speeds, decelerations, edge geometry |
| `PulloverInputs` | `pullover.py:40-45` | `speed_mps`, `lanes_to_right`, `right_lane_clear`, `lane_width_m`, `lateral_error_m` |
| `PulloverCommand` | `pullover.py:49-55` | `phase`, `lane_shift`, `edge_offset_m`, `target_speed_mps`, `right_blinker`, `done` |
| `ramp(current, goal, max_step)` | `pullover.py:58-61` | rate-limited step |
| `PulloverPlanner` | `pullover.py:64-148` | `start(now, speed)`; `update(now, inputs)` → command; `gave_up` flag |
| `MovePhase` | `pullover.py:151-155` | `SIGNAL "signalling right"`, `CHANGE "changing lane"`, `WAIT "waiting for a gap"`, `DONE "in the rightmost lane"` |
| `MoveCommand` | `pullover.py:159-163` | `phase`, `lane_shift`, `right_blinker`, `lanes_to_go` |
| `RightLaneMover` | `pullover.py:166-217` | keep right under lane assist: same lane-change rules, no stop; DONE is sticky until `start()` |
| `pure_pursuit_steer(...)` | `pullover.py:220-229` | steer toward a target in the car frame |
| `stanley_steer(...)` | `pullover.py:232-249` | Stanley lane tracking + curvature feed-forward; limits only the correction (`k` 0.8, `max_lateral_mps` 1.2) |
| `speed_command(speed, target)` | `pullover.py:252-260` | (throttle, brake) feed-forward + proportional; throttle ≤ 0.85 |

## Pull-over phases

```mermaid
stateDiagram-v2
  [*] --> SIGNAL: start(); speed ≥ 2 m/s
  [*] --> BRAKE: start(); speed < 2 m/s
  SIGNAL --> CHANGE_LANE: after 2 s
  CHANGE_LANE --> CHANGE_LANE: right lane clear and settled 2 s → shift one lane
  CHANGE_LANE --> EDGE: 0 lanes to the right held 1 s
  CHANGE_LANE --> BRAKE: right lane blocked 25 s (gave_up)
  EDGE --> BRAKE: at edge offset and lateral error < 0.3 m
  BRAKE --> DONE: target 0 and speed < 0.3 m/s
```

Speed (`pullover.py:129-139`):
- SIGNAL and CHANGE_LANE: down to 60 km/h;
- EDGE: down to 40 km/h, at 1.5 m/s²;
- blocked 3 s: 25 km/h, to let the traffic alongside pass;
- BRAKE: 0 at 2.0 m/s².

Edge offset: `max(0, lane width / 2 − 1.0 − 0.3)`, reached at 0.5 m/s sideways (`pullover.py:119-121`).
The blinker is on in SIGNAL, CHANGE_LANE and EDGE (`pullover.py:146`).

## Inputs and outputs

- **In:** `PulloverInputs` built by [[Module - drive]] from `AutoDriver.lane()` and `right_lane_clear()`
  (`drive.py:330-339`).
- **Out:** `PulloverCommand`, which `AutoDriver.drive(lane_shift, edge_offset_m, target_speed_mps, v)`
  turns into a `VehicleControl`. For keep right, `MoveCommand.lane_shift` goes into
  `AutoDriver.lane_steer()` (`drive.py:367`).

## Tests

- `sim/tests/test_pullover.py`, 15 tests:
  - `ramp` (`:25`)
  - full pull-over (`:31`)
  - 2 s signal (`:53`)
  - waits for a clear lane (`:61`)
  - already rightmost (`:69`)
  - brief zero reading (`:81`)
  - settling (`:93`)
  - edge inside the lane (`:102`)
  - about 2 m/s² stop (`:112`)
  - yield (`:129`)
  - give up (`:142`)
  - already stopped (`:154`)
  - steering signs (`:163`, `:170`)
  - `speed_command` (`:182`)
- `sim/tests/test_lane_mover.py`, 3 tests: one lane at a time (`:12`), waits for a gap (`:32`),
  already rightmost and sticky DONE (`:41`).
