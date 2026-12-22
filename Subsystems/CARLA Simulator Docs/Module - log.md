---
title: Module - log
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/log.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/log.py
  - sim/src/rtdms_sim/drive.py
---

# Module - log

Back to [[CARLA Simulator Docs]] · where files go: [[Sim Outputs]]

> [!warning] Uncommitted
> The `move_phase` column is new in the working tree (`log.py:38`).

## Job

The session log: one CSV row per tick, after one `# {json}` line with the run's settings. It stores
no images and no biometrics beyond what the car needs: alert pattern, eyes open yes / no. That follows
the project rule of no persistent biometric storage. Logs go to `sim/sessions/`, which is git-ignored
(`sim/src/rtdms_sim/log.py:1-5`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `FIELDS` | `log.py:15-49` | the column order |
| `SessionLog(directory, meta)` | `log.py:52-65` | opens `<dir>/<name>.csv`, writes the meta line and header; `row(dict)`, `close()` |
| `_fmt(v)` | `log.py:68-73` | value formatting |
| `read_session(path)` | `log.py:76-81` | read back (meta, rows) |

Rows are built by `drive.log_row()` (`drive.py:190-227`).

## Columns

| Group | Columns |
|---|---|
| time and state | `t`, `mode`, `alert`, `emergency`, `episode`, `dms_online`, `eyes_open` |
| speed | `speed_kmh`, `speed_cap_kmh` |
| controls | `driver_steer`, `driver_throttle`, `driver_brake`, `applied_steer`, `applied_throttle`, `applied_brake`, `assisting` |
| lane | `road_id`, `lane_id`, `lanes_to_right`, `lane_offset_m`, `heading_err_deg` |
| reactions | `pullover_phase`, `move_phase`, `hazards`, `took_over` |
| vehicle report | `v_quality`, `v_sdlp_m`, `v_sdlp_ratio`, `v_reversals_per_min`, `v_reversal_ratio`, `v_line_crossings_per_min`, `v_min_tlc_s`, `v_speed_sd_kmh` |

The meta line holds the app's `pad`, `fake_pi` and `pi`, plus `hz`, `map`, `input_shaping` and
`metrics` (`app.py:411`, `drive.py:361-372`). The runner's meta line holds `scenario`, `runner` and
`weave_from_s` (`runner.py:131-134`).

## Starting a log

- `--log [DIR]` from the start (`app.py:420-421`).
- **Share / L** toggles it while driving (`app.py:413-419`).
- The runner's `--log DIR`.

## Tests

No unit tests.
