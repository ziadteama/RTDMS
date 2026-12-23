---
title: Sim Car Reactions and Escalation
tags:
  - sim
  - carla
  - reactions
  - safety
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/reactions.py
  - sim/src/rtdms_sim/drive.py
  - sim/src/rtdms_sim/pullover.py
  - sim/src/rtdms_sim/autodrive.py
  - sim/src/rtdms_sim/bridge.py
  - fusion/src/dms_fusion/__init__.py
  - fusion/src/dms_fusion/emergency.py
  - fusion/src/dms_fusion/policy.py
---

# Sim Car Reactions and Escalation

Back to [[CARLA Simulator Docs]]. Code notes: [[Module - reactions]], [[Module - pullover]],
[[Module - drive]], [[Module - autodrive]]. The decisions behind the ladder (user decisions 2, 3 and
5) are in [[CARLA Driving Simulation Plan]] and [[CARLA Simulator Build Record]] §8.5.

> [!warning] Uncommitted
> Keep right in CAPPED (`RightLaneMover`, `Reaction.keep_right`) and the eating / drinking alert
> (D52) are in the working tree only (20 Dec). In the last commit, CAPPED only limited the speed and
> held the lane when your hands were off.

## The ladder

`ReactionMachine` turns the Pi's alert into a car mode (`sim/src/rtdms_sim/reactions.py:1-24`,
`:84-119`).

| Pi alert | Typical cause (fusion reason) | Car mode | What the car does |
|---|---|---|---|
| `none` | — | NORMAL | nothing |
| `short_beep` | `face distracted`, `lane departures`, `break reminder` | NORMAL | buzzer; for looking away also voice and the gaze frame; the car does not act |
| `repeated` | `face drowsy`, `eating or drinking`, `vehicle weaving` | CAPPED | 80 km/h limit; hands off: signal, move right lane by lane to the rightmost lane, lane assist holds it |
| `continuous` | `phone call`, `phone texting`, `phone sustained`, drowsy + weaving | CAPPED | the same at 60 km/h |
| `max` (no emergency) | `driver not responding` (eyes shut 8 s), `vehicle crash` | PULLOVER | signal, change lanes right, move to the lane edge, stop at 2 m/s², hazards |
| `max` + `emergency: "unresponsive"` | 10 s (watch) or 20 s (no watch) after `max` | PULLOVER (or stays STOPPED) | the SOS goes out from the phone; the car is already stopping |
| pull-over finished | — | STOPPED | brake 1.0 + hand brake, hazards |

Fusion reasons and levels: `fusion/src/dms_fusion/__init__.py:40-79`. Pattern ranks:
`ALERT_RANK = {"none": 0, "short_beep": 1, "repeated": 2, "continuous": 3, "max": 4}`
(`sim/src/rtdms_sim/bridge.py:18`).

```mermaid
stateDiagram-v2
  [*] --> NORMAL
  NORMAL --> CAPPED: pattern repeated / continuous
  CAPPED --> NORMAL: pattern clears
  NORMAL --> PULLOVER: rank 4 (max) or emergency, not latched
  CAPPED --> PULLOVER: rank 4 (max) or emergency, not latched
  PULLOVER --> STOPPED: planner DONE
  PULLOVER --> NORMAL: takeover (eyes open + steer ≥ 0.3 for 0.4 s)
  STOPPED --> NORMAL: takeover
  NORMAL --> WAITING: rank 4 with pull_over_on_max = False
  WAITING --> PULLOVER: emergency
  WAITING --> NORMAL: takeover
```

The update order matters (`reactions.py:84-119`):

1. A takeover is checked first, but only in a car-in-control mode: WAITING, PULLOVER or STOPPED
   (`CAR_IN_CONTROL`, `reactions.py:51`).
2. The latch clears when the episode changes or the rank drops below 4 (`reactions.py:96-102`).
3. PULLOVER goes on to STOPPED only when the planner is done. STOPPED stays.
4. `emergency` jumps to PULLOVER from any other mode, unless latched (`reactions.py:109-110`).
5. WAITING ends only by a takeover or the emergency (`reactions.py:111-112`).
6. Rank 4 (`max`) gives PULLOVER, or WAITING with the first ladder (`reactions.py:113-114`).
7. A capped pattern gives CAPPED; anything else gives NORMAL (`reactions.py:115-118`).

## Every threshold

### Sim side

| Threshold | Value | Where |
|---|---|---|
| Speed cap, `repeated` | 80 km/h | `sim/src/rtdms_sim/reactions.py:56-58` |
| Speed cap, `continuous` | 60 km/h | `sim/src/rtdms_sim/reactions.py:56-58` |
| WAITING speed (first ladder only) | 50 km/h | `sim/src/rtdms_sim/reactions.py:59` |
| Pull over on `max` (decision 5) | `True` | `sim/src/rtdms_sim/reactions.py:60` |
| Takeover steer (after deadzone) | `abs(stick) >= 0.3` | `sim/src/rtdms_sim/reactions.py:61` |
| Takeover hold time | 0.4 s | `sim/src/rtdms_sim/reactions.py:62` |
| Lane assist "hands off" | `abs(stick) < 0.15` (after deadzone), not reversing | `sim/src/rtdms_sim/drive.py:66`, `:365` |
| Stick deadzone | 0.08 | `sim/src/rtdms_sim/controller.py:18` |
| Easing to WAITING speed | 1.0 m/s² | `sim/src/rtdms_sim/drive.py:65` |
| Cap enforcement: brake when over | `v > cap + 1.5 m/s` → throttle 0, brake `min(0.4, 0.08 × (v − cap))` | `sim/src/rtdms_sim/drive.py:435-436` |
| Cap enforcement: hold | `v > cap − 1.0 m/s` → throttle `cap / 45` | `sim/src/rtdms_sim/drive.py:437-438` |
| STOPPED control | brake 1.0, hand brake on | `sim/src/rtdms_sim/drive.py:351` |
| Bridge poll period | 0.1 s (10 Hz) | `sim/src/rtdms_sim/bridge.py:92` |
| Bridge stale limit (→ offline) | 1.0 s | `sim/src/rtdms_sim/bridge.py:93` |
| HTTP timeout, GET and POST | 0.4 s | `sim/src/rtdms_sim/bridge.py:73`, `:78` |
| Crash impulse | > 2000 N·s | `sim/src/rtdms_sim/app.py:62`, `:536` |
| Crash flag on reports | 5 s | `sim/src/rtdms_sim/bridge.py:124` |
| "Driver took over" banner | 3 s | `sim/src/rtdms_sim/app.py:533` |
| Crash banner | 5 s | `sim/src/rtdms_sim/app.py:537` |

### Pull-over and keep right (`PulloverConfig`)

The pull-over and keep right share one config (`sim/src/rtdms_sim/pullover.py:23-36`).

| Field | Value | Used by | Meaning |
|---|---|---|---|
| `signal_s` | 2.0 s | both | blinker before the first lane change (`pullover.py:24`) |
| `change_speed_kmh` | 60 km/h | pull-over | speed while changing lanes (`pullover.py:25`) |
| `edge_speed_kmh` | 40 km/h | pull-over | speed while moving to the lane edge (`pullover.py:26`) |
| `slow_decel` | 1.5 m/s² | pull-over | slowing to those speeds (`pullover.py:27`) |
| `stop_decel` | 2.0 m/s² | pull-over | the final stop (`pullover.py:28`) |
| `settle_s` | 2.0 s | both | wait between lane changes (`pullover.py:29`) |
| `rightmost_confirm_s` | 1.0 s | both | "0 lanes to the right" must hold this long; junctions glitch (`pullover.py:30`) |
| `min_move_speed_mps` | 2.0 m/s | pull-over | slower than this at the start: brake in place (`pullover.py:31`) |
| `yield_after_s` | 3.0 s | pull-over | right lane blocked this long → slow down (`pullover.py:32`) |
| `yield_speed_kmh` | 25 km/h | pull-over | the yield speed (`pullover.py:33`) |
| `give_up_after_s` | 25.0 s | pull-over | never clear → stop in this lane (`pullover.py:34`) |
| `car_half_width_m` | 1.0 m | pull-over | edge goal (`pullover.py:35`) |
| `edge_margin_m` | 0.3 m | pull-over | edge goal = lane width / 2 − 1.0 − 0.3 (`pullover.py:36`, `:119`) |
| sideways edge speed | 0.5 m/s | pull-over | ramp toward the edge (`pullover.py:121`) |
| edge reached | lateral error < 0.3 m | pull-over | then BRAKE (`pullover.py:122-127`) |
| stopped | speed < 0.3 m/s | pull-over | then DONE (`pullover.py:129-132`) |

### Car's own driving (`AutoDriver`, `stanley_steer`, `speed_command`)

| Threshold | Value | Where |
|---|---|---|
| Right lane must be clear | no car from 20 m behind to 25 m ahead in the right lane (±1.9 m); never inside a junction | `sim/src/rtdms_sim/autodrive.py:169-187` |
| Following gap | 2 s + 5 m standstill | `sim/src/rtdms_sim/autodrive.py:160-167` |
| Lead-car search | 70 m ahead, ±1.6 m | `sim/src/rtdms_sim/autodrive.py:139-158` |
| Curve speed | sideways acceleration ≤ 3.0 m/s² over the next 120 m | `sim/src/rtdms_sim/autodrive.py:65-81` |
| Stanley gain `k` | 0.8 | `sim/src/rtdms_sim/pullover.py:237` |
| Max sideways closing speed | 1.2 m/s | `sim/src/rtdms_sim/pullover.py:238` |
| Throttle cap (auto) | 0.85; feed-forward `target / 45` + 0.12 × error | `sim/src/rtdms_sim/pullover.py:252-260` |

### Fusion side (timing the sim inherits)

| Threshold | Value | Where |
|---|---|---|
| Eyes shut → `max` (not responding) | 8.0 s | `fusion/src/dms_fusion/emergency.py:27` |
| Response window, watch worn | 10.0 s | `fusion/src/dms_fusion/emergency.py:28` |
| Response window, no watch | 20.0 s | `fusion/src/dms_fusion/emergency.py:29` |
| Response window, abnormal heart rate | 5.0 s | `fusion/src/dms_fusion/emergency.py:30` |
| Eyes open to cancel waiting | 1.5 s | `fusion/src/dms_fusion/emergency.py:31` |
| Alert hold after its cause ends | 3.0 s | `fusion/src/dms_fusion/policy.py:27` |
| Phone score alert | score ≥ 0.55 and sustained ≥ 300 ms | `fusion/src/dms_fusion/__init__.py:51-54` |
| Crash report freshness on the Pi | 3.0 s | `pi/src/rtdms_pi/state.py:94` |
| Fake Pi: eyes shut → face "drowsy" | 1.5 s | `sim/src/rtdms_sim/fake_pi.py:33` |

## Timeline: eyes shut and no response

These are the headless runner's numbers: scripted driver at 100 km/h, fake Pi, eyes shut at 10 s
(`sim/results/scenario_results.md`, 2 Dec run).

```mermaid
flowchart LR
  E["10 s<br/>eyes shut"] --> R["11.5 s<br/>repeated → CAPPED 80"]
  R --> M["18 s<br/>max → PULLOVER"]
  M --> S["28 s (watch) / 38 s (no watch)<br/>emergency → SOS"]
  M --> T["39.3 s<br/>STOPPED"]
```

| Event | No watch | Watch worn |
|---|---|---|
| `repeated` → CAPPED | 11.5 s | 11.5 s |
| `max` → PULLOVER | 18 s | 18 s |
| `emergency` (SOS) | 38.03 s | 28.03 s |
| STOPPED | 39.27 s | 39.27 s |
| `max` → stopped | 21.3 s | 21.3 s |

> [!note] Why the watch does not stop the car sooner
> The watch only shortens fusion's wait before the SOS (10 s instead of 20 s). Since decision 5,
> the car starts pulling over at `max`, so the stop time is the same (`reactions.py:12-15`).

## Keep right (CAPPED)

`RightLaneMover` (`sim/src/rtdms_sim/pullover.py:166-217`) uses the pull-over's lane-change rules
without the stop:

1. **SIGNAL** for `signal_s`, 2 s. If the first update already reads 0 lanes to the right, it goes
   straight to DONE with no signal (`pullover.py:188-189`).
2. **CHANGE**: one lane, once the right lane is clear and 2 s have passed since the last change.
3. **WAIT** while the right lane is not clear.
4. **DONE** once "0 lanes to the right" has held for 1 s. DONE stays until `start()` is called again,
   so a lane that appears later on the right, such as an on-ramp, is not taken (`pullover.py:166-170`).

`Drive` calls `mover.start()` on entering CAPPED (`drive.py:323-324`) and `mover.update()` every
CAPPED tick (`drive.py:361-364`). The move only steers when lane assist is on, which means your hands
are off. If you steer, the blinker and phase still update, but you drive (`drive.py:365-367`).

> [!warning] Keep right can take an exit lane
> "Rightmost lane" means the rightmost *driving* lane (`autodrive.py:13-26`). On Town04 that can be an
> exit lane, which the car then follows. In one 16 Dec Pi run this happened, and the scripted driver
> slowed to about 16 km/h on the ramp (`sim/README.md:241-242`).

## Lane assist

In CAPPED (and in NORMAL when the driver switched it on, [[Sim Controls#Lane assist]]), with `abs(stick) < 0.15`, `Drive` replaces your steering with
`AutoDriver.lane_steer(lane_shift, 0.0, v)` (`drive.py:365-367`). Any real steering input wins. Your
throttle is never raised above the cap: `throttle = min(throttle, cap_throttle)`, and
`brake = max(brake, cap_brake)` (`drive.py:353-358`).

While it steers, the car also slows for bends that need more than 5 m/s² sideways.

Hands off for 60 s on the motorway (22 Dec), furthest from the lane centre: 0.21 m at 50, 0.26 m at 90,
0.34 m at 110, 0.38 m at 130 and 0.51 m at 150 km/h (asked speed; it slows for the bends). Before the slip
correction it was 1.27 m at 110 and it left the lane at 130.

## Takeover and latching

- **Takeover:** `abs(stick) >= 0.3` held for 0.4 s, with the eyes judged open (`reactions.py:121-136`):
  - camera reading present: use `eyes_open`;
  - no camera reading: rank < 4, meaning fusion already saw a response;
  - DMS offline: steering alone counts.
- **Latch:** after a takeover, the same alert episode may not take control again. A new episode can,
  for example the escalation to emergency. The latch clears when the episode changes or the rank
  drops below 4 (`reactions.py:96-102`).
- **Offline DMS:** an offline or missing DMS never starts an action. It also never hands the wheel
  back by itself (tests `sim/tests/test_reactions.py:46`, `:52`).

> [!question] "Doors unlocked" is shown but not done
> The STOPPED banner, voice and CAR ACTIONS say "doors unlocked" (`explain.py:132`, `explain.py:135`, `explain.py:298`),
> and the ladder docstring lists it (`reactions.py:10`). No code in `sim/` unlocks a door. Is this
> meant as a display of what a real car would do?

## The SOS

The sim never sends an SOS. Fusion's `emergency` flag goes to the phone app, which sends it
([[Phone-Pi Link]], [[WhatsApp SOS Relay]]). The sim:
- shows "EMERGENCY - car is stopping in the rightmost lane" and says
  "Emergency. Sending S O S from the phone." (`explain.py:105-128`);
- lists "SOS — phone is calling for help" in CAR ACTIONS (`explain.py:301-302`);
- in STOPPED, shows the GPS position that goes with the SOS (`app.py:323-325`).

A crash is different. The sim reports it (`crash: true`) and the Pi turns it into
`emergency: "crash"` ([[Sim Architecture]], crash sequence).
