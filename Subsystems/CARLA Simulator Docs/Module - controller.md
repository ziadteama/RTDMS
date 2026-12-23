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
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/controller.py
  - sim/tests/test_controller.py
---

# Module - controller

Back to [[CARLA Simulator Docs]] · keys: [[Sim Controls]]

## Job

Gamepad or keyboard input → CARLA steer, throttle and brake. Pure: no pygame, no CARLA
(`sim/src/rtdms_sim/controller.py:1-12`).

A thumbstick is short and twitchy compared with a wheel, so steering goes through four steps:
1. **deadzone**: the stick never rests at exactly 0;
2. **expo curve**: fine control near the centre;
3. **less lock at speed**: a full stick at 100 km/h must not flip the car;
4. **low-pass filter**: no 1-frame jerks.

A key is all or nothing, so with `RawInput.keys` it skips these steps: the steering moves gradually to
`key_steer_limit(speed)` while the key is held, and back to centre when it is let go.

The same shaping is recorded with every session log, because it changes the lane-keeping metrics
(`drive.py:421`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `InputConfig` | `controller.py:17-24` | shaping settings |
| `RawInput` | `controller.py:34-39` | stick in −1..1 (right +), triggers in 0..1 |
| `Controls` | `controller.py:44-47` | shaped steer, throttle, brake |
| `deadzone(x, dz)` | `controller.py:54-59` | 0 inside the deadzone, then rescaled so ±1 is still reached |
| `expo_curve(x, expo)` | `controller.py:62-63` | `(1 − expo)·x + expo·x³` |
| `steer_lock(speed_kmh, cfg)` | `controller.py:66-72` | 1.0 up to 20 km/h, falling linearly to 0.35 at 110 km/h |
| `key_steer_limit(speed_kmh, cfg)` | `controller.py:75-77` | what a held steering key asks for at this speed |
| `stick_for(steer, speed_kmh, cfg)` | `controller.py:80-94` | inverse of the static shaping (bisection, 40 steps); the scripted driver uses it |
| `InputShaper` | `controller.py:97-128` | `update(raw, speed_kmh, dt)` → `Controls`; keeps the filter state; `reset()` |
| `Gearbox` | `controller.py:131-171` | D / R: `toggle(speed)` for the button, `update(raw, speed, driver_drives)` maps the pedals ([[Sim Controls#Reverse]]); uncommitted (22 Dec) |

## Keyboard steering, measured (22 Dec)

A simulated keyboard driver (looks 1.2 s ahead, holds a key at least 0.1 s) on the Town04 motorway, 25 s
per run (40 s for the setting in use). Share of the time with a wheel on a line, for a reaction time of 0.27 s / 0.40 s:

| Speed | Old (key = full stick) | 50 with 0.18 s | In use: 65 with 0.15 s |
|---|---|---|---|
| 50 km/h | 0 / 0 % | 0 / 0 % | 0 / 9 % |
| 70 km/h | 15 / 31 % | 0 / 0 % | 2 / 4 % |
| 90 km/h | 64 / 82 % | 0 / 0 % | 0 / 4 % |
| 110 km/h | 74 % / crash | 10 / 5 % (40 s: 17 / 26 %) | 0 / 16 % |
| 130 km/h | crash / crash | 68 / 69 % | not measured |

A weaker setting (`key_turn` 14-20) ran wide and crashed in the 110 km/h bends; a slower build-up made the
driver overcorrect. 28 with 0.25 s understeered for the user, and the user asked for a bit more than 50 with
0.18 s, so it is now 65 with 0.15 s. Going further costs control: 75 and 90 put a wheel on a line up to 12 %
of the time at 50-90 km/h. It is a model of a driver, not a person.

## Inputs and outputs

- **In:** `RawInput` from `app.Pad.read()`, `app.keyboard_input()` or `runner.ScriptedDriver.input()`;
  speed in km/h; tick `dt`.
- **Out:** `Controls`. [[Module - drive]] applies them in NORMAL and CAPPED.

## Constants (`InputConfig`)

| Field | Value | Line |
|---|---|---|
| `stick_deadzone` | 0.08 | `controller.py:18` |
| `trigger_deadzone` | 0.04 | `controller.py:19` |
| `expo` | 0.6 | `controller.py:20` |
| `full_lock_kmh` | 20.0 | `controller.py:21` |
| `high_speed_kmh` | 110.0 | `controller.py:22` |
| `high_speed_lock` | 0.35 | `controller.py:23` |
| `steer_time_constant_s` | 0.08 s (filter `alpha = dt / (τ + dt)`) | `controller.py:24`, `:111-116` |
| `key_lock` | 0.6: a held key at parking speed | `controller.py:25` |
| `key_turn` | 65.0: a held key = `key_turn / v²` (m/s) | `controller.py:28` |
| `key_ramp_s`, `key_return_s` | 0.15 s to full, 0.2 s back to centre | `controller.py:29`, `:30` |

> [!note] Deadzoned stick drives the reactions too
> `Drive` passes the deadzoned (not expo'd) stick to `ReactionMachine` and to the lane-assist
> "hands off" check (`drive.py:311`, `:365`). The thresholds 0.3 and 0.15 are in that space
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
