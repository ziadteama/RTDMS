---
title: Module - dashcam
tags:
  - sim
  - carla
  - module
  - dashcam
status: current
committed: false
module: sim/src/rtdms_sim/dashcam.py
tests:
  - sim/tests/test_dashcam.py
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/dashcam.py
  - sim/tests/test_dashcam.py
---

# Module - dashcam

Back to [[CARLA Simulator Docs]] · road clips: [[Module - replay_clips]] · files: [[Sim Outputs]]

> [!warning] Uncommitted
> In the last commit (`6f73a3b`) the dash cam kept the last seconds of the sim window itself
> (pygame-encoded JPEGs). The working tree keeps the driver camera's own JPEGs live. The road clips
> (front, rear) are rendered after the drive from the CARLA recorder ([[Module - replay_clips]]).
> `sim/tests/test_dashcam.py` changed with it.
>
> `sim/README.md:55-60` still describes front and rear cameras kept "always in memory". That is not
> what the working-tree code does: those clips are replayed after the drive.

## Job

The dash cam for live cameras, which today means the driver camera. It keeps the last seconds in
memory and saves them on a crash. Each channel feeds JPEGs, kept as they come in a ring of
`pre_s + post_s` seconds. A crash, or the V key, marks a moment. `post_s` later, each camera's clip
from `pre_s` before to `post_s` after is written as an MJPEG AVI. It uses the standard library only;
the files play in Windows Media Player and VLC (`sim/src/rtdms_sim/dashcam.py:1-9`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `write_avi(path, frames, fps, size)` | `dashcam.py:32-73` | MJPEG frames into an AVI (one stream, every frame a key frame, with an index) |
| `jpeg_size(data)` | `dashcam.py:76-88` | (width, height) from the JPEG header, without decoding |
| `stamp(surf, channel, when, lines)` | `dashcam.py:95-107` | camera name top left; time, speed, GPS at the bottom |
| `gps_text(lat, lon)` | `dashcam.py:110-111` | the GPS line |
| `DashCam` | `dashcam.py:114-214` | the ring buffer and saver |
| `DashCam.keep_jpeg(channel, jpeg)` | `dashcam.py:133-150` | keep a JPEG as it is, at most `fps` a second, any thread; restarts if the size changes |
| `DashCam.trigger(label)` | `dashcam.py:152-158` | mark the moment; a second trigger before the clip is written is ignored |
| `DashCam.poll(force)` | `dashcam.py:160-178` | once a frame: after `post_s`, cut each ring and save on a thread |
| `DashCam.status()`, `toast()` | `dashcam.py:195-208` | text for the HUD: what is kept or being saved; where the clip went, for 6 s; uncommitted (22 Dec) |
| `DashCam.close()` | `dashcam.py:210-214` | writes a clip still waiting for its after-crash seconds |

## Constants

| Value | Meaning | Line |
|---|---|---|
| `pre_s` 15.0 s | before the moment | `dashcam.py:118` |
| `post_s` 5.0 s | after the moment | `dashcam.py:119` |
| `fps` 15.0 | kept frame rate; the saved AVI uses the real measured rate | `dashcam.py:120`, `:187` |
| ring | `pre_s + post_s + 1` s | `dashcam.py:148-149` |

## Inputs and outputs

- **In:** driver-camera JPEGs from `MjpegReader.on_frame` (`app.py:467-468`); `trigger("crash")` or
  `trigger("manual")` from the app.
- **Out:** `<folder>/<label>_<yyyymmdd-HHMMSS>_driver.avi`. The default folder is `D:\RTDMS-dashcam`.

## Tests

`sim/tests/test_dashcam.py`, 5 tests:
- AVI frames and index (`:34`)
- a crash saves the seconds around it (`:41`)
- quitting right after a crash still writes (`:69`)
- the stamp is burned in (`:80`)
- driver JPEGs are kept as they are (`:89`)
