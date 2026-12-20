---
title: Module - fake_pi
tags:
  - sim
  - carla
  - module
  - fusion
status: current
committed: false
module: sim/src/rtdms_sim/fake_pi.py
tests:
  - sim/tests/test_fake_pi.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/fake_pi.py
  - sim/tests/test_fake_pi.py
  - fusion/src/dms_fusion/__init__.py
---

# Module - fake_pi

Back to [[CARLA Simulator Docs]] · when to use it: [[Sim Run Modes]]

> [!warning] Uncommitted
> The working tree adds `Driver.eating` (`fake_pi.py:49`), the `eating_drinking` phone flag passed to
> fusion (`:140`) and the `eating` scenario (`:72`).

## Job

A virtual driver run through the real fusion code, served on the Pi's endpoints. It lets you develop
and test the car's reactions without the hardware. The alert timings come from `dms_fusion` itself:
`EmergencyMonitor`, `decide`, `AlertPolicy`, `BreakReminder`. So "eyes shut → MAX at 8 s → EMERGENCY
20 s later" here is the same as on the Pi (`sim/src/rtdms_sim/fake_pi.py:1-14`).

| Port | Route | Shape |
|---|---|---|
| 8090 | `GET /alert` | Pi runtime shape: `pattern`, `reasons` (max 4), `t`, `t_src`, `emergency`?, `episode`? |
| 8090 | `POST /driver` | `{"eyes_closed": true, ...}`, or `{"ack": true}` |
| 8090 | `POST /vehicle` | vehicle report |
| 8080 | `GET /status` | camera server shape: `face`, `drowsiness.state`, `closure_ms`, `openness` |
| 8080 | `GET /stream.mjpg`, `POST /calibrate` | only when `serve()` gets `frames` / `on_calibrate` (webcam mode) |

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `DROWSY_AFTER_CLOSED_MS` | `fake_pi.py:33` | 1500: eyes shut this long → face state `drowsy` |
| `ACK_VALID_S` | `fake_pi.py:34` | 2.0 s: a watch "I'm OK" counts this long |
| `VEHICLE_STALE_S` | `fake_pi.py:35` | 3.0 s: a vehicle report counts this long |
| `FUSION_HAS_VEHICLE` | `fake_pi.py:36` | whether `decide()` takes `vehicle` |
| `Driver` | `fake_pi.py:40-50` | `face`, `eyes_closed`, `drowsy`, `distracted`, `call`, `texting`, `eating`, `worn` |
| `SCENARIOS` | `fake_pi.py:56-74` | timelines (below) |
| `FakePi.step()` | `fake_pi.py:109-164` | applies the timeline, computes closure and face state, runs `EmergencyMonitor.update` → `decide` → `AlertPolicy.update` |
| `FakePi.snapshot()` | `fake_pi.py:166-168` | (alert, camera, driver) |
| `serve(pi, host, runtime_port, camera_port, hz=10, frames, on_calibrate)` | `fake_pi.py:171-272` | HTTP servers + step loop |
| `main(argv)` | `fake_pi.py:275-319` | standalone: `--scenario`, `--timeline FILE`, `--host`, ports |

## Scenarios

| Name | Timeline (seconds → driver change) |
|---|---|
| `none` | — |
| `unresponsive` | 10 → eyes closed |
| `unresponsive_watch` | 0 → watch worn; 10 → eyes closed |
| `slump` | 10 → eyes closed; 20 → face lost |
| `recover` | 10 → eyes closed; 22 → eyes open |
| `drowsy` | 10 → drowsy; 40 → not drowsy |
| `distracted` | 10 → distracted; 18 → not |
| `phone` | 10 → call; 25 → no call; 35 → texting; 50 → no texting |
| `eating` | 10 → eating; 30 → not (uncommitted) |
| `late_drowsy` | 230 → drowsy (after a driving baseline) |

> [!warning] Known fusion gap
> Eyes shut, then the face lost **before** the 8 s trigger → no alarm at all (`fake_pi.py:60-61`,
> test `sim/tests/test_fake_pi.py:51`). It is listed in [[Open Items and Next Steps]] as needing a
> fusion decision.

## Tests

`sim/tests/test_fake_pi.py`, 8 tests:
- no watch waits 20 s (`:32`)
- watch 10 s (`:39`)
- slump still reaches emergency (`:45`)
- the known gap (`:51`)
- opening the eyes cancels (`:60`)
- a phone call is continuous (`:68`)
- manual changes and ack (`:74`)
- the camera payload (`:85`)
