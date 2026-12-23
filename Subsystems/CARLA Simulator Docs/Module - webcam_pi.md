---
title: Module - webcam_pi
tags:
  - sim
  - carla
  - module
  - face
status: current
committed: false
module: sim/src/rtdms_sim/webcam_pi.py
tests:
  - sim/tests/test_webcam_pi.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/webcam_pi.py
  - sim/tests/test_webcam_pi.py
---

# Module - webcam_pi

Back to [[CARLA Simulator Docs]] · when to use it: [[Sim Run Modes]] · face model: [[Face Subsystem]]

> [!warning] Uncommitted
> The working-tree change is the docstring only: it adds F9 for eating / drinking (`webcam_pi.py:15-16`).

## Job

The laptop webcam runs the real face model. Its output drives the real fusion code on the Pi's
endpoints, so the sim reacts to your own eyes with no Pi and no Pi camera
(`sim/src/rtdms_sim/webcam_pi.py:1-19`):

`webcam → dms_face FacePipeline → (face, eyes closed, drowsy, looking away) → FakePi (dms_fusion) →
:8090/alert, :8080/status`

It runs in the face venv (mediapipe), not the CARLA venv.

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `driver_changes(face_present, eyes_closed, state)` | `webcam_pi.py:32-39` | one face frame → fake-Pi driver fields; eyes closed only with a face |
| `ClosureHold(open_s=0.3)` | `webcam_pi.py:42-68` | keeps a confirmed closure through flicker and a nod; ends when the eyes are open for 0.3 s, the face is lost, or the head turns sideways |
| `PATTERN_BGR` | `webcam_pi.py:71-77` | alert colours in the preview window |
| `main(argv)` | `webcam_pi.py:80-205` | camera loop, calibration, preview, CSV log, fake Pi server |
| `FrameShare` | `webcam_pi.py:208-242` | newest annotated frame as JPEG for `/stream.mjpg` (about 15 fps, encoded on demand) and the calibrate request |
| `face_run_calibration(...)` | `webcam_pi.py:249-260` | runs the face model's calibration |

> [!info] Why `ClosureHold` exists
> The face model's blink detector restarts a closure on any frame it cannot trust: a single noisy
> frame, or the head nodding past the EAR pitch gate, which is exactly what a sleeping head does. Each
> restart set the 8 s emergency count back to zero, so a real sleep never reached the pull-over
> (`webcam_pi.py:43-50`). History: [[CARLA Simulator Build Record]] §8.3.

## Options

`--camera-index` (0), `--profile` (`webcam`), `--calibrate`, `--host` (127.0.0.1), `--runtime-port`
(8090), `--camera-port` (8080), `--break-after-s` (7200), `--no-window`, `--log FILE` (per-frame
CSV: eye state, head pose, closure, alert) (`webcam_pi.py:90-98`).

## Inputs and outputs

- **In:** the webcam frames, and the face profile `models/face/profiles/<profile>.json`.
- **Out:**
  - the fake Pi endpoints;
  - the preview window with the face mesh and the current alert;
  - an optional CSV.

`start.ps1` writes it to `sim\sessions\webcam_<time>.csv` (`start.ps1:65-66`).

> [!warning] The webcam CSV is per-frame face data
> `--log` writes eye state, head pose and closure per frame. That is biometric-derived data kept on
> disk. Delete the file when it is no longer needed (project rule: no persistent biometric storage).

## Tests

`sim/tests/test_webcam_pi.py`, 7 tests:
- eyes closed only with a face (`:5`)
- states map to flags (`:10`)
- the hold survives a nod (`:22`)
- the hold ends correctly (`:31`)
- never closed without a confirmed closure (`:42`)
- phone keys survive webcam frames (`:48`)
- a sleep with a nod reaches emergency (`:57`)
