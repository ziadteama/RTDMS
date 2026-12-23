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
status: implemented (real-hardware test pending)
updated: 2026-12-02
code_path: sim
---

# CARLA Driving Simulation Plan

↑ [[Home]] | [[Pi Runtime]] | [[Open Items and Next Steps]] | rules: [[Orchestration Playbook]]

> [!info] The full start-to-finish story (every request, decision, bug, fix and number) is in
> [[CARLA Simulator Build Record]].

**Idea.** A driver sits at a desk and drives a CARLA car with a **game controller**. The real
hardware watches them: Pi camera, Garmin watch, buzzer. The Pi's fusion decision goes to the
simulator, and the car reacts. At the top level, when the driver does not respond, the car
**pulls over to the rightmost lane and parks itself**. The driver's own driving (lane wobble, steering)
becomes an extra signal that confirms what the camera sees.

Real cars already do this. The industry calls the top level a *minimal-risk manoeuvre*, and
Mercedes, BMW and Tesla all ship emergency stop assists. Here it closes the loop from "we
detect" to "the vehicle acts", which a static demo cannot show.

---

## Status (built 2026-11-30, overnight)

**All six phases are built** in `sim/` (how to run: `sim/README.md`). Branches, all local,
nothing pushed:

| Branch | Contains |
|---|---|
| `fusion/vehicle-signal` (from `main`) | Phase 4 fusion + Pi change: `decide(vehicle=...)`, `POST /vehicle` on the Pi runtime |
| `sim/carla-sim` (from `main`, merges the branch above) | the whole `sim/` package, docs, results |

Merge `fusion/vehicle-signal` first, then `sim/carla-sim`.

| Phase | State | Evidence |
|---|---|---|
| 0 Drive with the pad | done; **not yet driven with a real PlayStation pad** (keyboard used so far) | 30 fps at 1280×720 Low; ~29 fps at 1920×1080 Epic full screen with 40 cars; input-shaping tests |
| 1 Bridge to the Pi | done | fake Pi runs the real fusion code; real `rtdms_pi` runtime ↔ sim bridge checked over local HTTP |
| 2 Car reacts, pull-over, takeover | done | 12/12 CARLA scenarios pass; every emergency stops in the rightmost lane, no collisions |
| 3 Driving-behaviour metrics | done | alert vs weaving separate clearly (reversal ratio 1.05 vs 3.6–5.9) |
| 4 Vehicle signal into fusion | done | weaving alone → REPEATED; with drowsy eyes → CONTINUOUS; baseline driving raises nothing |
| 5 Scenarios, latency, results | done | `sim/results/scenario_results.md`; link latency median ~50 ms, p95 ~110 ms |
| 6 Extras | done: traffic, weather/night, GPS of the stop, crash banner, break-reminder banner, CARLA recorder | traffic run: right lane blocked 11.9 s, car yields and finds gaps |

**Webcam mode (2026-12-01):** `rtdms_sim.webcam_pi` runs the real face model on the laptop
webcam and feeds the real fusion code on the Pi's ports, so the sim can be driven by real eyes
before the Pi camera is mounted (face venv `D:\CARLA\face-venv`; 30 fps, ~5 ms per frame on the
laptop). The phone stays on the F-keys. **Driven 2026-12-01 with real eye closures** (keyboard,
no pad): a real 8 s closure reached `max` and, after decision 5, the pull-over. Two fixes came out
of it: a confirmed closure now survives blink flicker and a head nod until the eyes are open
0.3 s (`ClosureHold` in `webcam_pi.py`; before, a nod reset the 8 s count), and the car pulls
over at `max` (decision 5). Each webcam session logs per frame to `sim/sessions/webcam_*.csv`.

**Realism launcher (2026-12-02):** `sim/start.ps1` starts everything in one command: CARLA at
**Epic** quality rendering off screen (the GPU only draws the driver's view), the webcam Pi, and
the driving window **full screen** (`--fullscreen`, desktop resolution), clear noon, 40 cars.
Measured ~29 fps at 1920×1080 on the RTX 4060 laptop (3.6 GB VRAM). Town04's default weather
looks grey and foggy at Epic, so ClearNoon is the default. Options: `-Weather`, `-Traffic`,
`-Quality Low -Windowed` (hot laptop), `-FakePi`, `-Stop`. Still game-like: the cockpit view
shows a lot of dashboard, there is no engine or road sound, and Town04 is the only map installed.

**Not done, needs people and hardware:** driving with the real Pi, camera, watch and pad; the
volunteer sessions (protocol in `sim/README.md`); calibrating the vehicle thresholds on them.

### Results (headless runner, scripted driver at 100 km/h)

| Scenario | Alerts | Car | Unresponsive (`max`) → stopped |
|---|---|---|---|
| unresponsive (no watch) | repeated 11.5 s, max 18 s, emergency 38 s | pulls over 18 s, stopped 39.3 s | **21.3 s**, rightmost lane, +0.65 m |
| unresponsive (watch worn) | emergency 28 s (SOS sooner) | same | 21.3 s |
| unresponsive in traffic | same | waits for gaps (right lane blocked 1.3 s) | **22.6 s** |
| night, heavy rain | same | same | 21.3 s |
| recover | max 18 s | pull-over starts, driver takes over | — |
| weaving (camera says alert) | repeated at 209 s (9 s after weaving starts) | 80 km/h + lane-keep assist, no crash | — |
| weaving + drowsy eyes | repeated 209 s → continuous 230 s | 60 km/h + lane-keep assist | — |
| baseline (alert driving, 300 s) | none | — | — |

Since decision 5 (2026-12-01) the clock runs from `max`; before, the car waited for
`emergency` and stopped ~62 s into the run instead of ~39 s. Full table:
`sim/results/scenario_results.md`.

### Decisions made while building (Claude, user asleep; review)

1. **Lane-keep assist at REPEATED and CONTINUOUS.** Promoted from optional: without it a driver
   whose eyes shut drifts unsteered for the 8 s before WAITING, and at 100 km/h on a bend that
   left the lane in the runs. Hands on the stick always win.
2. **The car keeps control once it has it.** An offline DMS never *starts* an action, but in
   WAITING / pull-over / stopped only a takeover hands the wheel back; a dropped link does not.
   If the DMS is offline, a deliberate steer alone counts as takeover (eyes cannot be checked).
3. **After a takeover**, the same alert episode cannot take control again; a new one (the
   escalation to emergency) can.
4. **Pull-over in traffic:** waits for a clear right lane (20 m behind, 25 m ahead); after 3 s
   blocked it slows to 25 km/h so traffic passes; after 25 s it stops in its lane, hazards on.
   Already slower than 2 m/s when the emergency fires (a jam): stops in place.
5. **Vehicle thresholds (fusion, stubs):** weaving = SDLP ≥ 2.5× baseline and ≥ 0.35 m, or
   reversals ≥ 3× baseline and ≥ 20/min → REPEATED alone, CONTINUOUS with drowsy eyes; lane
   departures ≥ 2/min → SHORT_BEEP alone, REPEATED when looking away. MAX stays the emergency.
6. **Driving window = the driver's own driving.** While the car steers, the 60 s window pauses
   and the verdict holds. Otherwise a weaving alert switches on lane-keep assist, the assisted
   seconds push the evidence out, the alert drops and the driver drifts again (seen in CARLA).
7. **Vehicle reports go stale after 3 s** on the Pi (same principle as the camera's stale input).
8. CARLA runs **synchronous at 30 Hz** (not 20), paced to real time.

### Findings for the team

- **Fusion gap (fixed 22 Dec, [[Project Log 2026-11]] D58):** the closure count needed a visible face. A
  driver whose eyes shut and who slumps out of the camera view *before* the 8 s trigger raised no
  alarm at all. Now a closure of 1.5 s or more keeps counting while the eyes cannot be seen
  (`sim/tests/test_fake_pi.py::test_slumping_out_of_view_before_the_trigger_escalates_on_time`).
- The face pipeline's microsleep (>1.5 s closure) is what makes REPEATED fire 1.5 s after the
  eyes shut; WAITING needs 8 s. That 6.5 s gap is why lane-keep assist matters.
- Town04 has real `Shoulder` lanes (decision 2 kept the rightmost lane anyway) and on/off-ramp
  junctions where CARLA snaps to ramp connectors; the lane tracker handles it.
- **Looking down reads as eyes closed** (webcam, 2026-12-01): glancing at the keyboard lowers
  the lids enough for the face model to call them closed, and the pitch guard (25°) does not
  catch a glance. With a pad there is no reason to look down; on the Pi it is worth a check.
- CARLA's Tesla steers only 70–80 % of the commanded angle at highway speed (steering curve);
  the car's own driving compensates.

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
5. **Pull over as soon as the driver stops responding (2026-12-01).** The car starts the
   pull-over at `max` (eyes shut 8 s), not at `emergency` 10–20 s later. The SOS still waits for
   `emergency`, so a short doze stops the car without messaging anyone. Pulling over is
   reversible (steer with the eyes open); the old ladder (`max` holds the lane at 50 km/h) is
   kept as `ReactionConfig(pull_over_on_max=False)`. This replaces the WAITING row of the
   reaction ladder below.

---

## Risks

| Risk | Mitigation |
|---|---|
| CARLA plus the camera stream plus the Pi on one laptop/hotspot stutters | sync mode at 30 Hz, the Pi does all the vision; Epic + full screen holds ~29 fps at 1080p, and `start.ps1 -Quality Low -Windowed` is the fallback |
| The gamepad makes SDLP noisy | per-driver baseline (C6), smoothing in `controller.py`, report the input device |
| People drive worse in a sim than in a car | say so in the report; use the sim to show the *reaction chain* and *relative* changes, not absolute road accuracy |
| Pull-over cuts into traffic | E4 right-lane check before moving; tests with traffic on |
| Wi-Fi drop between the Pi and the laptop | stale `/alert` → "DMS offline", the car never acts on old data |
