---
title: Sim Testing
tags:
  - sim
  - carla
  - testing
status: current
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/tests/
  - sim/src/rtdms_sim/runner.py
  - sim/src/rtdms_sim/report.py
  - sim/src/rtdms_sim/latency.py
  - sim/results/scenario_results.md
---

# Sim Testing

Back to [[CARLA Simulator Docs]]

## Unit tests

```powershell
cd sim; D:\CARLA\venv\Scripts\python.exe -m pytest; D:\CARLA\venv\Scripts\python.exe -m ruff check src tests
```

The command is from `sim/README.md`, "Test". The unit tests cover the pure modules and need no CARLA
server; the runner is the CARLA check. pytest settings are `testpaths = ["tests"]`, `addopts = "-q"`
(`sim/pyproject.toml`).

> [!success] Run on 22 Dec 2026
> `python -m pytest` in `sim/`: **105 passed** (working tree, uncommitted files included).

| Test file | Tests | Covers | Module note |
|---|---|---|---|
| `test_bridge.py` | 11 | alert / camera parsing, staleness, invalid payloads, vehicle outbox, crash flag, URLs | [[Module - bridge]] |
| `test_camera_view.py` | 4 | the Lane assist button, multipart reader, newest frame, fake Pi stream and calibrate | [[Module - camera_view]] |
| `test_controller.py` | 14 | keyboard steering, deadzone, expo, speed lock, filter, reset, clamping, inverse shaping, reverse gear | [[Module - controller]] |
| `test_dashcam.py` | 5 | AVI writer, crash clip window, clip on quit, stamp, driver JPEGs | [[Module - dashcam]] |
| `test_driving_metrics.py` | 10 | reversals, baseline, weaving, lane changes, paused window, report rate, JSON | [[Module - driving_metrics]] |
| `test_explain.py` | 9 | gaze warning, keep-right text, announcer rules, SOS, actions, phrases, flip suppression | [[Module - explain]] |
| `test_fake_pi.py` | 9 | real fusion timings (20 s / 10 s), slump before and after the trigger, open eyes out of view, cancel, phone, ack, camera payload | [[Module - fake_pi]] |
| `test_lane_mover.py` | 3 | keep right: one lane at a time, waits for a gap, already rightmost | [[Module - pullover]] |
| `test_phone.py` | 3 | choosing the phone, a live H.264 stream (needs ffmpeg), the demo phone (needs node and Chrome or Edge) | [[Module - phone]] |
| `test_pullover.py` | 15 | pull-over phases, signal, gaps, settle, edge, 2 m/s² stop, yield, give up, steering laws, speed command | [[Module - pullover]] |
| `test_reactions.py` | 12 | the ladder, emergency, offline DMS, takeover, latching, first ladder | [[Module - reactions]] |
| `test_rear_view.py` | 3 | rear camera distance lines, colours and mirroring of the camera picture | [[Module - drive]] |
| `test_webcam_pi.py` | 7 | face → driver flags, closure hold, nod, phone keys, sleep reaches emergency | [[Module - webcam_pi]] |
| **Total** | **105** | | |

> [!warning] Uncommitted tests
> `test_explain.py` and `test_lane_mover.py` are new. `test_dashcam.py` and `test_reactions.py` are
> modified (20 Dec working tree).

Modules with no unit tests, because they need CARLA, pygame or a display:
- [[Module - app]]
- [[Module - drive]]
- [[Module - autodrive]]
- [[Module - runner]]
- [[Module - hud]]
- [[Module - sound]]
- [[Module - replay_clips]]
- [[Module - world_extras]]
- [[Module - report]]
- [[Module - log]]
- [[Module - latency]]

## Headless CARLA scenarios

With the CARLA server running:

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.runner --all --quiet --out results\runs
```
```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.report results\runs > results\scenario_results.md
```

The runner drives a scripted driver through each scenario on simulation time, about 7× faster than
real time. The fake Pi runs the real fusion code (`sim/README.md:179-181`). The scenario definitions
are in [[Module - runner]], and the PASS rules in [[Module - report]].

> [!note] The README says 12 scenarios; the code has 13
> `sim/README.md:180` counts 12. `RUNNER_SCENARIOS` has 13, because `eating` was added on 16 Dec
> (`runner.py:50-67`).

### Committed results: 2 Dec, 12 / 12 pass

From `sim/results/scenario_results.md` (committed 2 Dec). Headless runner, CARLA 0.9.16, Town04
highway, scripted driver at 100 km/h. Times are seconds from the scenario start.

| Scenario | Expected | Alerts | Car | Result |
|---|---|---|---|---|
| baseline | no alert, driver drives | — | — | PASS |
| distracted | short beep, driver drives | short_beep 10 s | — | PASS |
| drowsy | repeated: 80 km/h cap + lane-keep assist | repeated 10 s | speed limited 10 s | PASS |
| phone | continuous: 60 km/h cap + lane-keep assist | continuous 10 s | speed limited 10 s | PASS |
| recover | pull-over starts, then the driver takes the car back | repeated 11.5 s, max 18 s | speed limited 11.5 s, pulling over 18 s | PASS |
| slump | stops in the rightmost lane | repeated 11.5, max 18, emergency 38.03 | stopped 39.27 s | PASS |
| unresponsive | stops in the rightmost lane | repeated 11.5, max 18, emergency 38.03 | stopped 39.27 s | PASS |
| unresponsive_night_rain | stops in the rightmost lane at night in heavy rain | same as unresponsive | stopped 39.27 s | PASS |
| unresponsive_traffic | stops in the rightmost lane, waiting for gaps | same as unresponsive | stopped 40.57 s, right lane blocked 1.3 s | PASS |
| unresponsive_watch | stops in the rightmost lane, sooner (watch) | emergency 28.03 s | stopped 39.27 s | PASS |
| weaving | vehicle-only alert, lane-keep assist, no crash | repeated 209.13 s | speed limited 209.13 s | PASS |
| weaving_drowsy_eyes | escalates to continuous when eyes agree | repeated 209.13 s, continuous 230 s | speed limited 209.13 s | PASS |

No collisions in any run. History and discussion: [[CARLA Simulator Build Record]] §9.

> [!warning] The committed results predate keep right
> On 2 Dec, drowsy and phone ended with "2 lane(s) to the right": keep right did not exist yet. The
> `eating` scenario did not exist either. The working-tree `report.py` now fails drowsy, eating and
> phone unless keep right reaches "in the rightmost lane".

### Working-tree run: 16 Dec

From [[Project Log 2026-11]] (16 Dec entry):
- **12 / 12 runnable scenarios pass.** Drowsy, eating and phone reach the rightmost lane.
- **The 60-car `unresponsive_traffic` scenario crashes** inside CARLA's `world.tick()` (stack overflow).
  The committed code crashes the same way, so it is not caused by keep right (`sim/README.md:243-244`).

> [!question] 16 Dec results are not in `results/`
> `sim/results/` still holds the 2 Dec files. The 16 Dec per-scenario numbers are not saved in the
> repo. Re-run the runner and the report to refresh them.

## Link latency

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.latency --trials 20
```

Result: median ~50 ms, p95 ~110 ms at 10 Hz polling (`sim/README.md:186-187`). See [[Module - latency]].

## On the real hardware

- **Latency:** film the driver's face and the sim screen in one video (a phone at 60 fps). Count the
  frames between the eyes closing, the buzzer, and the hazard lights or banner. Repeat 5× per driver
  (`sim/README.md:186-190`).
- **Volunteer protocol** (10–20 drivers, ~15 min each): `sim/README.md:192-200`.
- **Where the Pi tests stand:** [[CARLA Simulator Build Record]] §16 and [[Project Log 2026-11]].
