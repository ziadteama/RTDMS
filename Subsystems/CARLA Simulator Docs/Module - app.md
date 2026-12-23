---
title: Module - app
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/app.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/app.py
---

# Module - app

Back to [[CARLA Simulator Docs]] · options: [[Sim Setup and Launch]] · keys: [[Sim Controls]]

> [!warning] Uncommitted
> In the working tree (20 Dec):
> - sound and announcer (`app.py:397-398`, `:547-553`);
> - `situation_now()` (`:299-316`);
> - `--no-sound` and F9;
> - the CAR ACTIONS, subtitle and gaze drawing (`:476-514`);
> - the dash cam split: live driver channel + road clips from the CARLA recorder (`:367-376`, `:401-410`, `:540-571`).
>
> The old `car_banner()` was removed.

## Job

The driving window. You drive a CARLA car with a PlayStation pad while the RTDMS driver monitor
watches you (`sim/src/rtdms_sim/app.py:1-20`). Run it as `python -m rtdms_sim.app`.

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `DRIVER_KEYS` | `app.py:50-60` | F1–F9 → fake-Pi driver fields |
| `CRASH_IMPULSE` | `app.py:62` | 2000 N·s; lighter scrapes do not raise the crash banner |
| `DEFAULT_LOG_DIR` | `app.py:63` | `sim/sessions` |
| `DEFAULT_DASHCAM_DIR` | `app.py:64` | `D:/RTDMS-dashcam` |
| `Args` | `app.py:68-94` | parsed options |
| `parse_args(argv)` | `app.py:98-221` | all options ([[Sim Setup and Launch]]) |
| `Pad` | `app.py:224-251` | first SDL game controller, hot-plugged; `read()` → `RawInput` or `None` |
| `keyboard_input()` | `app.py:254-261` | W/S/A/D and arrow keys |
| `DriverControl` | `app.py:264-302` | F-keys → in-process fake Pi or `POST /driver` |
| `vehicle_line(out)` | `app.py:305-316` | HUD line: "driving: learning your baseline" or SDLP, ratio, reversals |
| `situation_now(out, took_over_until, crash, sim)` | `app.py:319-336` | `describe()` plus the GPS position when STOPPED |
| `main(argv)` | `app.py:360-640` | setup, loop, cleanup |
| `save_road_clips(...)` | `app.py:643-665` | renders the front / rear clips after the drive, with a note on screen |

## `main()` in order

1. **Pi source** (`app.py:363-383`):
   - `--fake-pi`: in-process `FakePi` + `serve()` on 127.0.0.1:8090 / :8080;
   - `--pi` or `--alert-url`: a `PiBridge`, with `POST /vehicle` unless `--no-vehicle`;
   - `--driver-keys`: F-keys go to `/driver`.
2. **Window** (`app.py:386-395`): full screen uses the desktop size, then the real surface size (display
   scaling can change it). Caption `RTDMS driving sim`.
3. **Sound** (`app.py:397-398`): `Sound(not --no-sound)`, `Announcer()`, `prepare(known_phrases())`.
4. **CARLA** (`app.py:400-425`):
   - `Sim`, weather (night turns the headlights on), `Drive`;
   - traffic, collision sensor;
   - the recorder at `<dashcam>/drive_<time>.log`, or `--record`.
   On a setup failure the server is handed back unfrozen and empty.
5. **Driver cam and dash cam** (`app.py:448-468`): `DriverCam` on `<camera>/stream.mjpg`; `DashCam`
   keeps the driver stream's JPEGs as they come; `mark()` records a `Moment`.
6. **Loop** (`app.py:483-614`):
   - events → keys;
   - input (pad, keyboard or scripted driver);
   - `drive.step()`;
   - crash check;
   - blit;
   - `situation_now()` → `Announcer` → `Sound.say()`;
   - buzzer;
   - gaze frame, driving panel, CAR ACTIONS, status, banner, driver cam, dash cam badge, subtitle;
   - `clock.tick(hz)`.
7. **Cleanup** (`app.py:618-640`):
   - close sound, dash cam, driver cam, log and bridge;
   - stop the recorder;
   - release traffic, close the sim;
   - render road clips if there were moments;
   - delete its own recorder log (kept with `--record`).

## Constants and timings

| Value | Meaning | Line |
|---|---|---|
| 2000 N·s | crash impulse | `app.py:62` |
| 5 s | crash banner | `app.py:537` |
| 3 s | "Driver took over" banner | `app.py:533` |
| `4 + len(text) / 14` s | subtitle on screen | `app.py:605` |
| 100 km/h | `--scripted-driver` cruise | `app.py:431` |

## Inputs and outputs

- **In:**
  - pad, keyboard and mouse;
  - the Pi or fake Pi over HTTP;
  - the CARLA server on `--host:--port`.
- **Out:**
  - the window;
  - sound;
  - `POST /vehicle` and the crash flag;
  - session CSVs;
  - dash cam AVIs ([[Sim Outputs]]).

## Tests

No unit tests (it needs pygame, a display and CARLA). Its pure helpers live in [[Module - explain]],
[[Module - controller]] and [[Module - reactions]], which are tested. It is checked by running it
([[Sim Testing]]).
