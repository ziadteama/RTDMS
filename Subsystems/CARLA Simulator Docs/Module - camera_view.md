---
title: Module - camera_view
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/camera_view.py
tests:
  - sim/tests/test_camera_view.py
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/camera_view.py
  - sim/tests/test_camera_view.py
---

# Module - camera_view

Back to [[CARLA Simulator Docs]] · history: [[CARLA Simulator Build Record]] §16.4

> [!warning] Uncommitted (22 Dec)
> The panel was redrawn with the HUD's look: plain words instead of pattern names, a coloured edge only
> during an alert, no glow or viewfinder brackets.

## Job

The driver cam: the DMS camera's live stream inside the sim window, with Calibrate, Reset and Lane assist buttons.
The camera server (the Pi's runtime, or the webcam Pi) serves:
- `/stream.mjpg`, a multipart JPEG stream;
- `POST /calibrate`.

A background thread keeps only the newest JPEG; the window decodes it once per new frame. Nothing here
decides anything: the panel shows what the camera and fusion already say
(`sim/src/rtdms_sim/camera_view.py:1-7`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `ALERT` | `camera_view.py:23-29` | fusion pattern → words and colour, for example `continuous` → "Steady tone" |
| `CALIBRATION_TEXT` | `camera_view.py:30-36` | the camera server's `calibration_step` → what to do |
| `CLOSURE_LIMIT_MS` | `camera_view.py:37` | 8000 ms: the eyes-shut meter's end (fusion's emergency trigger) |
| `read_part(stream)` | `camera_view.py:40-55` | one JPEG from a multipart stream (parts carry `Content-Length`) |
| `MjpegReader` | `camera_view.py:58-102` | newest frame; reconnects forever; never blocks; `latest()` → (seq, jpeg, age, fps) |
| `post_calibrate(url)` | `camera_view.py:105-111` | empty `POST /calibrate` |
| `Button` | `camera_view.py:114-124` | clickable button with a key hint |
| `DriverCam` | `camera_view.py:127-318` | the right-hand panel |
| `DriverCam.panel_width(screen_w)` | `camera_view.py:190-191` | `max(260, min(480, screen_w // 5))` |
| `DriverCam.draw(surf, pi, cam)` | `camera_view.py:193-279` | live view; face, eyes and alert; eyes-shut meter; calibration coach; buttons |

## Inputs and outputs

- **In:**
  - `<camera>/stream.mjpg`;
  - `PiState` from [[Module - bridge]];
  - the raw camera `/status` as `bridge.camera_info`;
  - clicks, K and R.
- **Out:**
  - the panel;
  - `POST /calibrate`;
  - `on_reset()`, which resets the car;
  - JPEGs to [[Module - dashcam]] through `reader.on_frame`.

`--no-cam` hides the panel. It also needs a bridge with a camera URL (`app.py:448-451`).

## Tests

`sim/tests/test_camera_view.py`, 3 tests: `read_part` order (`:21`), the newest frame (`:29`), the fake
Pi serves the stream and calibrate (`:50`).
