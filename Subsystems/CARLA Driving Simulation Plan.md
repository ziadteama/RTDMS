---
title: "CARLA Driving Simulation — the car reacts to the driver monitor (plan, Nov 2026)"
tags:
  - subsystem
  - simulation
  - fusion
  - testing
  - plan
aliases:
  - CARLA sim
  - driver-in-the-loop sim
  - pull-over sim
status: in-progress
updated: 2026-11-30
code_path: sim
---

# CARLA Driving Simulation Plan

↑ [[Home]] | [[Pi Runtime]] | [[Open Items and Next Steps]] | rules: [[Orchestration Playbook]]

**Idea.** A driver sits at a desk and drives a CARLA car with a **game controller**. The real
hardware watches them: Pi camera, Garmin watch, buzzer. The Pi's fusion decision goes to the
simulator, and the car reacts. At the top level, when the driver does not respond, the car
**pulls over to the rightmost lane and parks itself**. The driver's own driving (lane wobble, steering)
becomes an extra signal that confirms what the camera sees.

Real cars already do this. The industry calls the top level a *minimal-risk manoeuvre*, and
Mercedes, BMW and Tesla all ship emergency stop assists. Here it closes the loop from "we
detect" to "the vehicle acts", which a static demo cannot show.

---

## What is already in place

| Piece | State |
|---|---|
| CARLA 0.9.16 (UE4) | Installed at `D:\CARLA\CARLA_0.9.16` on the laptop (RTX 4060 with 8 GB). Smoke test passed 2026-11-30. 0.9.16 was chosen over 1.0 (UE5), which is built for 16 GB+ cards. |
| Python client | `D:\CARLA\venv` (Python 3.11: `carla==0.9.16`, `numpy<2`, `pygame`). |
| Fusion decision over HTTP | The Pi runtime's `GET /alert` returns `pattern`, `reasons`, `episode` and `emergency`. Port **8090** in the live-demo setup (`demo/dashboard/server.py`), 8080 by default. |
| Escalation logic | `fusion/src/dms_fusion/emergency.py`: eyes shut 8 s → **WAITING** (pattern `max`, reason "driver not responding"), then 10 s with the watch / 20 s without / 5 s with abnormal HR → **EMERGENCY** (`"emergency": "unresponsive"`). |
| SOS | The phone app and the WhatsApp relay already run the SOS when EMERGENCY fires. |

**Phases 1–3 need no change on the Pi.** The sim only *reads* `/alert`. The only Pi/fusion change
is Phase 4.

---

## All the options (what we can add)

Marked **core** (needed for the demo), **strong** (adds real value for the report) or
**optional**.

### A. The Pi drives the car

| # | Option | Value |
|---|---|---|
| A1 | **Fusion bridge.** Read `/alert` 10× a second and show it on a HUD. If the Pi goes quiet, show "DMS offline" and the car does nothing on its own. | core |
| A2 | **Reaction ladder.** Each alert level maps to one car behaviour (table below). | core |
| A3 | **Pull-over manoeuvre.** Indicate, check the right lane, move to the rightmost driving lane and its right edge, slow at about 2 m/s², stop, park brake, hazards on, unlock doors. | core |
| A4 | **Driver takeover.** A deliberate steering input with the eyes open again cancels the pull-over (decision 3). A twitch must not cancel it, the same rule as "wrist motion is not a response". | core |
| A5 | **Speed cap / adaptive cruise when drowsy.** The cap tightens with each alert level. | strong |
| A6 | **Lane-keep nudge.** A small steering correction at REPEATED or above. | optional |

**Reaction ladder:**

| `/alert` | Meaning | Car does |
|---|---|---|
| `none` | normal | nothing |
| `short_beep` | glance away / break reminder | HUD icon only (the real buzzer does the alerting) |
| `repeated` | drowsiness | HUD warning, speed capped at 80 km/h |
| `continuous` | phone call / texting | HUD warning, speed capped at 60 km/h |
| `max`, no `emergency` | **WAITING**: eyes shut, no response yet | hazards on, slows gently, keeps its lane, HUD countdown |
| `max` + `emergency: unresponsive` | **EMERGENCY** | **pull-over (A3)**; the SOS runs on the phone as it does today |

### B. In-car display (HMI)

| # | Option | Value |
|---|---|---|
| B1 | Cockpit camera view, speedometer, alert banner with the fusion reasons. | core |
| B2 | Pull-over countdown ("Stopping the car in 6 s — open your eyes and steer to cancel"). | core |
| B3 | Hazard lights and indicators visible on the car (CARLA vehicle light state). | core |
| B4 | In-sim chime. Off by default: the real buzzer is the alert under test. | optional |

### C. Driving behaviour as a signal

The simulator knows the exact steering angle and lane position, so the classic drowsiness
measures come almost free:

| # | Measure | What it catches |
|---|---|---|
| C1 | **SDLP**: standard deviation of lateral position in the lane, over 60 s | wobbling / drifting |
| C2 | **Steering reversal rate**: steering direction changes larger than a small gap, per minute | the drowsy pattern of long still periods, then sharp corrections |
| C3 | **Lane departures** per minute (CARLA lane-invasion sensor) | drifting out of lane |
| C4 | **Time to lane crossing** | about to leave the lane |
| C5 | Speed variability | inattentive throttle |
| C6 | **Per-driver baseline**: the first 3 min of alert driving, then z-scores against it | needed because a gamepad stick is twitchier than a wheel |

These become a `vehicle` report (scores plus a `quality` value). Fusion decides what they do,
which keeps the repo rule that models score and fusion decides.

> [!warning] Honesty note for the report
> In a real car, steering angle comes from the CAN bus (a plain OBD port usually does not give
> it), and lane position needs a road-facing camera. In the sim both are free. Say so, and
> present C1–C6 as "what the vehicle signal adds when available".

### D. Scenarios, logging, evidence

| # | Option | Value |
|---|---|---|
| D1 | **Session log**: one row per tick with the time, `/alert`, speed, steering, lane offset, C1–C5 and the car's state. | core |
| D2 | **Latency**: from eyes shut → Pi alert → car reaction → car stopped. Gives real numbers against the <500 ms target. | strong |
| D3 | **Scripted scenarios**: monotonous night highway (drowsiness), "your phone rings" prompt (call / texting), slump (unresponsive), sunglasses / glare (camera quality). | strong |
| D4 | **Fake Pi server** that replays a recorded `/alert` timeline, so the car logic can be built and tested with no hardware. | core (dev) |
| D5 | CARLA recorder replays of each run, for video in the presentation. | optional |
| D6 | Weather and night (CARLA weather presets) for the day/night test matrix. | optional |

### E. Emergency extras

| # | Option | Value |
|---|---|---|
| E1 | **Sim GPS**: turn the stop point into latitude/longitude (CARLA `transform_to_geolocation`) and show it as "location sent with the SOS". | optional |
| E2 | **Crash**: CARLA collision sensor → the existing crash-SOS path. | optional |
| E3 | **Break reminder → rest area**: when `break_reminder` fires, the HUD shows the next rest stop and the car can route to a parking spot. | optional |
| E4 | Traffic (CARLA Traffic Manager) so the pull-over has to check the right lane for real. | strong |

---

## Controller

A **PlayStation** pad (DualShock 4 / DualSense) read through SDL's game-controller layer
(`pygame._sdl2.controller`), which gives the same names on any pad. Keyboard fallback (W/A/S/D)
when no pad is connected. Our own client, not CARLA's `manual_control.py`, so the HUD, the bridge
and the logging live in one place.

| Input | Action |
|---|---|
| Left stick X | steering: deadzone, cubic response curve, less lock at speed, smoothing |
| R2 | throttle |
| L2 | brake |
| Cross | toggle reverse |
| Triangle | switch camera (cockpit / chase) |
| Options | reset the car to the start point |
| Share / Create | start / stop session logging (Phase 3) |

A USB steering wheel can replace the pad later by changing only this mapping.

---

## Where the code goes

A new zone **`sim/`** (branch `sim/<topic>`, the same trunk-based rule as the other zones). It runs on
the laptop with `D:\CARLA\venv`, never on the Pi.

```
sim/
  README.md
  pyproject.toml            # python 3.11, carla==0.9.16, pygame, numpy<2
  src/rtdms_sim/
    controller.py           # gamepad → steer/throttle/brake (deadzone, curve, smoothing)
    bridge.py               # poll Pi /alert; stale → "DMS offline"
    reactions.py            # PURE state machine: alert → car mode (normal/capped/waiting/pull-over/stopped)
    pullover.py             # waypoint path to the rightmost lane edge + speed profile
    driving_metrics.py      # PURE: SDLP, reversals, departures, TLC, baseline
    hud.py                  # pygame overlay
    log.py                  # session CSV
    app.py                  # main loop: CARLA sync mode at 30 Hz
  tools/fake_pi.py          # replays an /alert timeline on :8090
  tests/                    # pure-logic tests, no CARLA needed
```

`reactions.py` and `driving_metrics.py` are **pure and take time as an input**, like
`emergency.py` and `policy.py`, so they are unit-tested without CARLA. CARLA runs in
**synchronous mode at 30 Hz**, paced to wall-clock time, so physics and logs are repeatable and
the car moves at real speed.

---

## Phased plan

Each phase ends in something you can show and a test that proves it.

### Phase 0 — drive it with the controller
- `controller.py` + a minimal `app.py`: spawn the car on **Town04** (a highway loop in the base
  package), cockpit camera, speedometer.
- **Done when:** you can drive 5 min at 100 km/h without fighting the stick, and the deadzone and
  curve are tuned and recorded in the README.
- **Status 2026-11-30 (branch `sim/phase0-controller`): built, pad tuning open.** Runs at
  29.7 fps (1280×720, 30 Hz sync). 8 input-shaping tests pass. A scripted lane-follow through
  the same input shaping held the lane within 0.44 m for 20 s at up to 67 km/h with no
  collisions, and the exit restores the server's async mode and removes the car. **Not yet
  checked with a real PlayStation pad** (none was connected), so the deadzone/expo values are
  defaults until someone drives with it.
- Found while building: the Town04 highway is 4 lanes each way **with `Shoulder` lanes** on the
  right. Decision 2 (stop in the rightmost driving lane) stands; the shoulder is there if it is
  ever reopened.

### Phase 1 — the bridge, read-only
- `bridge.py` + `tools/fake_pi.py` + an HUD banner. Laptop on the Pi hotspot, reading
  `http://<pi>:8090/alert`.
- **Done when:** with the real Pi, shutting your eyes shows `max` on the HUD; pulling the Pi's
  network shows "DMS offline" within 1 s; the fake Pi replays a timeline identically each run.

### Phase 2 — the car reacts (the core demo)
- `reactions.py` (ladder + takeover) and `pullover.py`, plus hazards, speed caps and the countdown.
- The pull-over target is the right edge of the rightmost driving lane (decision 2).
- **Done when:** in tests, every row of the reaction ladder holds; a twitch or a brake press does
  not cancel the pull-over, and steering with the eyes open does. With the real hardware: eyes
  shut → hazards at ~8 s → car stopped at the right edge of the rightmost lane, and the phone SOS
  fires. Recorded on video.

### Phase 3 — measure driving behaviour
- Lane-invasion sensor + `driving_metrics.py` (C1–C6) + `log.py`.
- **Done when:** tests pass on synthetic steering traces (a steady trace gives low SDLP, an
  injected weave gives high SDLP); one alert session and one "drowsy" session (weaving on
  purpose) clearly separate in the log.

### Phase 4 — driving behaviour into fusion (the only Pi change)
- The sim POSTs a `vehicle` report to the Pi runtime ~1× a second: `{sdlp_z, reversal_z,
  departures_per_min, quality}`.
- `decide(vehicle=...)` gets new, tested rules. Per decision 1, the vehicle signal may alert on
  its own.
- Branches: fusion change on `fusion/<topic>`, Pi endpoint on `pi/<topic>`, Docker tests green.
- **Done when:** drowsy eyes + weaving escalates faster than drowsy eyes alone; weaving alone
  raises its own alert; a stale or low-quality vehicle report changes nothing.

### Phase 5 — scenarios and evidence
- D2 latency, D3 scenarios, 3–5 volunteers, results table for the report.
- **Done when:** a table of detection → reaction → stop times per scenario and per driver.

### Phase 6 — optional extras
- E1 GPS in the SOS, E2 crash → SOS, E3 rest area, E4 traffic, D6 weather.

**Order of value:** 0 → 1 → 2 gives the demo. 3 → 4 gives the new research contribution.
5 gives the numbers. 6 only if there is time.

---

## Decisions (user, 2026-11-30)

1. **Driving behaviour may alert on its own.** A vehicle-only alert is allowed (lane departure,
   sustained wobble or reversals above the driver's baseline). With the camera agreeing, it
   escalates further. The Phase 4 rules must be tuned against false alarms, because this is a new
   way to alert with no camera check.
2. **Pull-over target: the rightmost lane.** The car stops at the right edge of the rightmost
   driving lane with hazards on. It does not look for a shoulder, so the Phase 2 shoulder check
   is dropped.
3. **Takeover = steering with the eyes open again.** A deliberate steering input counts only
   while the driver's eyes are open; a brake press alone does not cancel. "Eyes open" comes from
   the Pi. Note: `/alert` only drops out of `max` after the eyes stay open 1.5 s plus the policy's
   3 s hold, so Phase 2 should read eye state more directly (the camera `/status` or a new field)
   to keep takeover responsive.
4. **Controller: PlayStation** (DualShock 4 / DualSense), read through SDL's standard
   game-controller layout, so Cross/Circle/Square/Triangle map without per-model tables.

---

## Risks

| Risk | Mitigation |
|---|---|
| CARLA plus the camera stream plus the Pi on one laptop/hotspot stutters | CARLA at Low quality (`-quality-level=Low`), sync mode at 30 Hz, the Pi does all the vision |
| The gamepad makes SDLP noisy | per-driver baseline (C6), smoothing in `controller.py`, report the input device |
| People drive worse in a sim than in a car | say so in the report; use the sim to show the *reaction chain* and *relative* changes, not absolute road accuracy |
| Pull-over cuts into traffic | E4 right-lane check before moving; tests with traffic on |
| Wi-Fi drop between the Pi and the laptop | stale `/alert` → "DMS offline", the car never acts on old data |
