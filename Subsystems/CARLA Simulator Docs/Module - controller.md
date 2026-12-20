---
title: Module - controller
tags:
  - sim
  - carla
  - module
status: current
committed: true
module: sim/src/rtdms_sim/controller.py
tests:
  - sim/tests/test_controller.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/controller.py
  - sim/tests/test_controller.py
---

# Module - controller

Back to [[CARLA Simulator Docs]] · keys: [[Sim Controls]]

## Job

Gamepad or keyboard input → CARLA steer, throttle and brake. Pure: no pygame, no CARLA
(`sim/src/rtdms_sim/controller.py:1-10`).

A thumbstick is short and twitchy compared with a wheel, so steering goes through four steps:
1. **deadzone**: the stick never rests at exactly 0;
2. **expo curve**: fine control near the centre;
3. **less lock at speed**: a full stick at 100 km/h must not flip the car;
4. **low-pass filter**: no 1-frame jerks.

The same shaping is recorded with every session log, because it changes the lane-keeping metrics
(`drive.py:369`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `InputConfig` | `controller.py:15-22` | shaping settings |
| `RawInput` | `controller.py:26-31` | stick in −1..1 (right +), triggers in 0..1 |
| `Controls` | `controller.py:35-38` | shaped steer, throttle, brake |
| `deadzone(x, dz)` | `controller.py:45-50` | 0 inside the deadzone, then rescaled so ±1 is still reached |
| `expo_curve(x, expo)` | `controller.py:53-54` | `(1 − expo)·x + expo·x³` |
| `steer_lock(speed_kmh, cfg)` | `controller.py:57-63` | 1.0 up to 20 km/h, falling linearly to 0.35 at 110 km/h |
| `stick_for(steer, speed_kmh, cfg)` | `controller.py:66-80` | inverse of the static shaping (bisection, 40 steps); the scripted driver uses it |
| `InputShaper` | `controller.py:83-107` | `update(raw, speed_kmh, dt)` → `Controls`; keeps the filter state; `reset()` |

## Inputs and outputs

- **In:** `RawInput` from `app.Pad.read()`, `app.keyboard_input()` or `runner.ScriptedDriver.input()`;
  speed in km/h; tick `dt`.
- **Out:** `Controls`. [[Module - drive]] applies them in NORMAL and CAPPED.

## Constants (`InputConfig`)

| Field | Value | Line |
|---|---|---|
| `stick_deadzone` | 0.08 | `controller.py:16` |
| `trigger_deadzone` | 0.04 | `controller.py:17` |
| `expo` | 0.6 | `controller.py:18` |
| `full_lock_kmh` | 20.0 | `controller.py:19` |
| `high_speed_kmh` | 110.0 | `controller.py:20` |
| `high_speed_lock` | 0.35 | `controller.py:21` |
| `steer_time_constant_s` | 0.08 s (filter `alpha = dt / (τ + dt)`) | `controller.py:22`, `:97-102` |

> [!note] Deadzoned stick drives the reactions too
> `Drive` passes the deadzoned (not expo'd) stick to `ReactionMachine` and to the lane-assist
> "hands off" check (`drive.py:266`, `:318`). The thresholds 0.3 and 0.15 are in that space
> ([[Sim Car Reactions and Escalation]]).

## Tests

`sim/tests/test_controller.py`, 9 tests:
- deadzone (`:16`)
- expo (`:24`)
- steer lock (`:30`, `:39`)
- filter ramp (`:44`)
- reset (`:53`)
- clamping (`:61`)
- `stick_for` inverse (`:70`)
- resting triggers (`:81`)
