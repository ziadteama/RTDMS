---
title: Sim Outputs
tags:
  - sim
  - carla
  - outputs
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/log.py
  - sim/src/rtdms_sim/dashcam.py
  - sim/src/rtdms_sim/replay_clips.py
  - sim/src/rtdms_sim/runner.py
  - sim/src/rtdms_sim/report.py
  - sim/src/rtdms_sim/sound.py
  - sim/.gitignore
---

# Sim Outputs

Back to [[CARLA Simulator Docs]]

| Output | Where | Made by | In git? |
|---|---|---|---|
| Session CSV, per tick | `sim/sessions/<name>.csv` | `--log`, Share / L, runner `--log` | no (`log.py:5`) |
| Webcam CSV, per frame | `sim/sessions/webcam_<yyyyMMdd_HHmmss>.csv` | `start.ps1` webcam mode → `webcam_pi --log` | no |
| Runner JSON | `--out DIR`, e.g. `sim/results/runs/<scenario>.json` | `rtdms_sim.runner` | yes: `sim/results/runs/` (2 Dec files) |
| Results table | `sim/results/scenario_results.md` | `rtdms_sim.report` | yes (2 Dec) |
| Driver dash cam clip | `D:\RTDMS-dashcam\<label>_<yyyymmdd-HHMMSS>_driver.avi` | `DashCam` | no (outside the repo) |
| Road dash cam clips | `D:\RTDMS-dashcam\<label>_<yyyymmdd-HHMMSS>_front.avi`, `_rear.avi` | `render_clips` after the drive | no |
| CARLA recorder log | `D:\RTDMS-dashcam\drive_<yyyymmdd-HHMMSS>.log` (deleted after the clips) or `--record FILE` (kept) | app | no |
| Voice cache | `sim/voice_cache/*.wav` | `Sound` / `synthesize` | no (`sim/.gitignore`) |
| Console | stdout | app, runner | — |

## Session log (CSV)

- **Format:** one `# {json}` meta line, then a CSV header and one row per tick (`log.py:1-5`). The
  columns are listed in [[Module - log]].
- **The meta line** holds the input shaping and the metrics config, because both change the lane
  metrics (`drive.py:361-372`).
- **Privacy:** no images, no biometrics beyond alert pattern and eyes open yes / no (`log.py:1-5`).

## Dash cam

> [!warning] Uncommitted
> The live driver channel plus the replayed road clips are working-tree code (20 Dec). See
> [[Module - dashcam]] and [[Module - replay_clips]].

- **A crash** (impulse > 2000 N·s, `app.py:55`) or **V** marks a moment (`app.py:404-407`, `:445-446`).
  A second mark before the clip is written is ignored (`dashcam.py:154-160`).
- **Driver clip:** written 5 s after the moment, from 15 s before to 5 s after. 15 fps kept; the AVI
  uses the real measured rate (`dashcam.py:118-120`, `:162-195`).
- **Road clips:** made when the drive ends, by replaying the recorder log from 15 s before to 5 s
  after each moment at 15 fps (`replay_clips.py:34-66`). Stamped with the camera name, date and time,
  speed and GPS (`dashcam.py:95-107`, `replay_clips.py:122-130`).
- **Format:** MJPEG in AVI, standard library only. It plays in Windows Media Player and VLC
  (`dashcam.py:5-6`).
- **Settings:** `--dashcam DIR` changes the folder; `--no-dashcam` turns it off (`app.py:160-167`).

> [!warning] The driver clip shows a real face
> With the real Pi or the webcam, `_driver.avi` is video of the driver. Keep it only with consent and
> delete it after use.

## Runner JSON

One file per scenario: `scenario`, `seed_spawn`, `events` (each change of alert, emergency, mode,
pull-over phase or keep-right phase, with time, speed and lanes to the right) and `summary`
(`runner.py:107-111`, `:197-209`, `:242-272`). The summary keys are listed in [[Module - runner]].

## Results table

`rtdms_sim.report` prints two Markdown tables (`report.py:63-104`):
1. **Scenarios:** expected, alerts with onset times, car modes with onset times, unresponsive →
   stopped, final lane, right lane blocked, collisions, PASS / FAIL.
2. **Driving-behaviour metrics** per scenario and part (before / after weave): good reports, max SDLP,
   max SDLP ratio, max reversals /min, max reversal ratio, max line crossings /min.

Example output: `sim/results/scenario_results.md` ([[Sim Testing]]).

## Console

The app prints:
- the recorder start (`app.py:376`);
- `logging to <path>` (`app.py:416`);
- dash cam saves (`dashcam.py:194`, `app.py:569`);
- `N frames, average X fps at WxH` on exit (`app.py:525`).
