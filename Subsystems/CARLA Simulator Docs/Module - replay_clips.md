---
title: Module - replay_clips
tags:
  - sim
  - carla
  - module
  - dashcam
status: current
committed: false
module: sim/src/rtdms_sim/replay_clips.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/replay_clips.py
  - sim/src/rtdms_sim/drive.py
  - sim/src/rtdms_sim/app.py
---

# Module - replay_clips

Back to [[CARLA Simulator Docs]] · driver clip: [[Module - dashcam]] · files: [[Sim Outputs]]

> [!warning] New, uncommitted
> `replay_clips.py` is a new file in the working tree (not in git).

## Job

The road dash cam clips, rendered after the drive from CARLA's recorder log. Filming the road live
costs the driving loop two extra cameras and JPEG encoding all the time. Instead:
1. the recorder logs every actor each tick, which is cheap;
2. a crash only marks the moment;
3. when the drive ends, each moment is replayed with front and rear cameras on the hero car.

The output is `crash_<date>-<time>_front.avi` and `_rear.avi`, stamped like a dash cam with time,
speed and GPS (`sim/src/rtdms_sim/replay_clips.py:1-7`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `Moment` | `replay_clips.py:28-31` | `t` (seconds since the recording started, sim time), `label` (`crash` / `manual`), `when` (wall clock) |
| `render_clips(client, log_path, moments, folder, weather, pre_s=15, post_s=5, fps=15, progress)` | `replay_clips.py:34-66` | sync mode at `1/fps`, optional weather, one replay per moment; restores the settings |
| `_render_one(...)` | `replay_clips.py:69-146` | `replay_file(log, start, duration)`, finds the `hero`, attaches `DASHCAMS`, ticks, stamps, JPEG-encodes, writes the AVI |
| `_image_for(q, frame)` | `replay_clips.py:149-156` | the camera image for this frame (5 s timeout) |

## How it works

- **When it runs:** after the drive, once the live actors are gone (`render_clips` docstring;
  `app.py:540-543`).
- **The window:** it shows "Saving dash cam clips from the recording (i of n)..."
  (`app.py:557-562`).
- **Speed:** a replayed car is moved, not driven, so it reports no velocity. Speed comes from the
  distance moved per frame, smoothed 0.7 / 0.3 (`replay_clips.py:108-113`).
- **Camera mounts** (`drive.py:41-52`):
  - front: x 0.55, z 1.42, pitch 2, 1280×720, FOV 120;
  - rear: x −1.9, z 1.3, yaw 180, pitch −2, 960×540, FOV 120.
- **The recorder file:** by default it is `<dashcam folder>/drive_<time>.log`, deleted after the
  clips are made. With `--record FILE` it is kept (`app.py:370-376`, `:544-545`).
- **If CARLA is gone:** `save_road_clips` prints the error and the driver clip is still there
  (`app.py:567-571`).

> [!note] Why `start.ps1` closes the window instead of killing it
> The clips need CARLA still running after the drive. `Stop-Sim` closes the driving window like Esc
> and waits up to 180 s before it kills CARLA (`sim/start.ps1:29-37`).

## Tests

No unit tests (needs CARLA). The AVI writer and stamp it uses are tested in `sim/tests/test_dashcam.py`.
