---
title: Module - reactions
tags:
  - sim
  - carla
  - module
  - safety
status: current
committed: false
module: sim/src/rtdms_sim/reactions.py
tests:
  - sim/tests/test_reactions.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/reactions.py
  - sim/tests/test_reactions.py
---

# Module - reactions

Back to [[CARLA Simulator Docs]] · full ladder and thresholds: [[Sim Car Reactions and Escalation]]

> [!warning] Uncommitted
> `Reaction.keep_right` and the CAPPED keep-right behaviour were added in the working tree on
> 16 Dec (`reactions.py:27-33`, `:73`, `:145`).

## Job

What the car does about the Pi's alert. Pure state over injected time: no CARLA, no pygame
(`sim/src/rtdms_sim/reactions.py:1`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `Mode` | `reactions.py:43-48` | `NORMAL "normal"`, `CAPPED "speed limited"`, `WAITING "holding lane"`, `PULLOVER "pulling over"`, `STOPPED "stopped"` |
| `CAR_IN_CONTROL` | `reactions.py:51` | WAITING, PULLOVER, STOPPED: the modes a takeover can end |
| `ReactionConfig` | `reactions.py:55-62` | caps, waiting speed, `pull_over_on_max`, takeover steer and hold |
| `Reaction` | `reactions.py:66-74` | `mode`, `speed_cap_kmh`, `hazards`, `car_steers`, `hand_brake`, `lane_assist`, `keep_right`, `took_over` |
| `ReactionMachine.update(now, pi, steer, pullover_done)` | `reactions.py:84-119` | one step of the ladder |
| `ReactionMachine._takeover(...)` | `reactions.py:121-136` | eyes OK + `abs(steer) >= 0.3` held 0.4 s |
| `ReactionMachine._reaction(...)` | `reactions.py:138-154` | builds the `Reaction` for the mode |

## Reaction per mode (`_reaction`)

| Mode | `speed_cap_kmh` | `hazards` | `car_steers` | `hand_brake` | `lane_assist` | `keep_right` |
|---|---|---|---|---|---|---|
| NORMAL | — | no | no | no | no | no |
| CAPPED | 80 or 60 | no | no | no | yes | yes |
| WAITING | 50 | yes | yes | no | no | no |
| PULLOVER | — | yes | yes | no | no | no |
| STOPPED | 0 | yes | yes | yes | no | no |

## Inputs and outputs

- **In:** `now` (injected clock), `PiState | None` from [[Module - bridge]], the deadzoned stick, and
  `pullover_done` from [[Module - pullover]].
- **Out:** `Reaction`, used by [[Module - drive]], [[Module - explain]] and [[Module - hud]].

## Constants (`ReactionConfig`)

| Field | Value | Line |
|---|---|---|
| `caps_kmh` | `{"repeated": 80.0, "continuous": 60.0}` | `reactions.py:56-58` |
| `waiting_speed_kmh` | 50.0 | `reactions.py:59` |
| `pull_over_on_max` | `True` (decision 5) | `reactions.py:60` |
| `takeover_steer` | 0.3 | `reactions.py:61` |
| `takeover_hold_s` | 0.4 s | `reactions.py:62` |

## Rules in the docstring

`reactions.py:15-33`:
- Pulling over is reversible: steer with the eyes open.
- A takeover needs deliberate steering with the eyes open (user decision 3). If the DMS is offline,
  steering alone counts.
- After a takeover the same episode may not take control again.
- Lane assist (CAPPED) holds the lane when your hands are off. With hands off it also moves right
  (user request 16 Dec).

## Tests

`sim/tests/test_reactions.py`, 12 tests:
- the ladder, including `keep_right` (`:23`)
- emergency → pull-over (`:41`)
- an offline DMS never acts (`:46`) and keeps control (`:52`)
- WAITING does not end by itself (`:59`)
- takeover rules (`:65`, `:84`)
- latching (`:91`, `:105`)
- offline takeover (`:114`)
- unknown camera (`:123`)
- first ladder (`:132`)
