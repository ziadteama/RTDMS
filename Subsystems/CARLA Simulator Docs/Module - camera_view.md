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
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/camera_view.py
  - sim/tests/test_camera_view.py
---

# Module - camera_view

Back to [[CARLA Simulator Docs]] · history: [[CARLA Simulator Build Record]] §16.4

> [!warning] Uncommitted
> The working tree adds `DriverCam.panel_width()` as a static method, so the HUD can leave room for the
> panel (`camera_view.py:190-192`). It also adds the reader's `on_frame` hook that feeds the dash cam.

## Job

The driver cam: the DMS camera's live stream inside the sim window, with Calibrate and Reset buttons.
The camera server (the Pi's runtime, or the webcam Pi) serves:
- `/stream.mjpg`, a multipart JPEG stream;
- `POST /calibrate`.

A background thread keeps only the newest JPEG; the window decodes it once per new frame. Nothing here
decides anything: the panel shows what the camera and fusion already say
(`sim/src/rtdms_sim/camera_view.py:1-7`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `ALERT_COLOR` | `camera_view.py:25-31` | glow colour per pattern |
| `CALIBRATION_TEXT` | `camera_view.py:32-38` | the camera server's `calibration_step` → what to do |
| `CLOSURE_LIMIT_MS` | `camera_view.py:39` | 8000 ms: the eyes-shut meter's end (fusion's emergency trigger) |
| `read_part(stream)` | `camera_view.py:42-57` | one JPEG from a multipart stream (parts carry `Content-Length`) |
| `MjpegReader` | `camera_view.py:60-104` | newest frame; reconnects forever; never blocks; `latest()` → (seq, jpeg, age, fps) |
| `post_calibrate(url)` | `camera_view.py:107-113` | empty `POST /calibrate` |
| `Button` | `camera_view.py:116-126` | clickable button with a key hint |
| `DriverCam` | `camera_view.py:129-337` | the right-hand panel |
| `DriverCam.panel_width(screen_w)` | `camera_view.py:190-192` | `max(300, min(440, screen_w // 4))` |
| `DriverCam.draw(surf, pi, cam)` | `camera_view.py:194-278` | viewfinder, alert glow, eye-closure meter, calibration coach, buttons |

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

`--no-cam` hides the panel. It also needs a bridge with a camera URL (`app.py:397-400`).

## Tests

`sim/tests/test_camera_view.py`, 3 tests: `read_part` order (`:21`), the newest frame (`:29`), the fake
Pi serves the stream and calibrate (`:50`).
