---
title: Module - explain
tags:
  - sim
  - carla
  - module
  - hmi
status: current
committed: false
module: sim/src/rtdms_sim/explain.py
tests:
  - sim/tests/test_explain.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/explain.py
  - sim/tests/test_explain.py
---

# Module - explain

Back to [[CARLA Simulator Docs]] · drawn by [[Module - hud]] · spoken by [[Module - sound]]

> [!warning] New, uncommitted
> `explain.py` and `sim/tests/test_explain.py` are new files in the working tree (16 Dec, D52).

## Job

What is happening, in words: the banner, the spoken line and the car-actions list. Pure: no pygame,
no CARLA (`sim/src/rtdms_sim/explain.py:1-6`).
- `describe()` turns the DMS state and the car's reaction into one `Situation`.
- `Announcer` decides when a line is spoken: a new situation, a change inside it, or a reminder while
  it lasts.
- `actions()` lists everything the car is doing right now.

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `PATTERN_COLOR`, `RED`, `GREEN`, `AMBER` | `explain.py:16-23` | colours |
| `BUZZER_TEXT` | `explain.py:25-30` | buzzer pattern → words for CAR ACTIONS |
| `CAUSES` | `explain.py:33-42` | fusion reason → (what was seen, advice); the first match is the main cause |
| `Situation` | `explain.py:46-57` | `group`, `key`, `title`, `detail`, `color`, `intro`, `update`, `repeat`, `repeat_s`, `urgent`, `gaze` |
| `cause(pi)` | `explain.py:60-65` | the first `CAUSES` entry in the Pi's reasons |
| `describe(...)` | `explain.py:68-199` | the one thing to tell the driver now, or `None` |
| `capped_intro(seen, advice, cap, done)` | `explain.py:202-204` | "… Moving to the right lane. Lane assist on. Speed limited to N kilometres per hour." |
| `FIXED_PHRASES` | `explain.py:207-222` | every fixed line |
| `known_phrases(caps=("80","60"))` | `explain.py:225-231` | every line the sim may say, made up front |
| `Announcer` | `explain.py:234-266` | when to speak |
| `actions(...)` | `explain.py:269-303` | (what, state, colour) rows for CAR ACTIONS |

## Causes

| Fusion reason | Seen | Advice |
|---|---|---|
| `phone call` | Phone call detected | Please put the phone down. |
| `phone texting` | Texting detected | Please put the phone down. |
| `phone sustained` | Phone in use | Please put the phone down. |
| `eating or drinking` | Eating or drinking detected | Please keep both hands on the wheel. |
| `face drowsy` | Drowsiness detected | Please take a break soon. |
| `vehicle weaving` | The car is weaving in its lane | Please concentrate on the road. |
| `lane departures` | Repeated lane departures | Please stay in your lane. |
| `face distracted` | Looking away from the road | Please look at the road. |

## `describe()` priority

The first match wins (`explain.py:68-199`):

| # | Situation | Title | Repeat | Urgent |
|---|---|---|---|---|
| 1 | crash | Collision detected | — | yes |
| 2 | WAITING | Driver not responding - car is holding the lane | every 10 s | yes |
| 3 | PULLOVER | Driver not responding / EMERGENCY - car is stopping in the rightmost lane | every 12 s | yes |
| 4 | STOPPED | Car stopped safely - hazards on, park brake set, doors unlocked | — | no |
| 5 | took over | Driver took over | — | no |
| 6 | CAPPED | "{seen} - keeping right, max {cap} km/h" | every 30 s | no |
| 7 | break reminder | Time for a break | — | no |
| 8 | gaze (NORMAL + face distracted) | EYES ON THE ROAD | "Please look at the road." every 6 s | yes, `gaze=True` |
| 9 | other alert | the cause, or EMERGENCY - driver unresponsive | — | no |

`None` when the DMS is offline or the pattern is `none` and nothing above applies.

## `Announcer` rules

`explain.py:234-266`:
- **A new group:** say its `intro`, unless the same group was introduced within `REINTRO_S` (20 s), or
  5 s for urgent ones. Fusion can flip between two alerts every second; each is explained once, not on
  every flip (`explain.py:253-259`).
- **The same group with a new key:** say the `update`, for example "Now in the right lane. Lane assist
  is holding the lane."
- **The same key:** say the `repeat` every `repeat_s`.
- **A capped situation ends:** say "All clear. Speed limit lifted. You have full control."

## CAR ACTIONS rows

`explain.py:269-303`:
- Speed limit ("80 km/h - slowing down" when more than 2 km/h over);
- Steering (car in control) or Lane assist (ON / ready);
- Keep right (phase, lanes to go);
- Pull-over phase;
- Hazard lights, or the right indicator;
- Park brake;
- Buzzer;
- SOS.

## Tests

`sim/tests/test_explain.py`, 9 tests:
- gaze warning (`:18`)
- each cause explains keep right (`:25`)
- the announcer: start, change, reminder, clear (`:40`)
- a new cause starts over (`:54`)
- gaze reminder (`:61`)
- pull-over SOS (`:69`)
- actions (`:78`)
- known phrases (`:86`)
- flipping alerts (`:92`)
