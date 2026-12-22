---
title: Module - runner
tags:
  - sim
  - carla
  - module
  - testing
status: current
committed: false
module: sim/src/rtdms_sim/runner.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/runner.py
---

# Module - runner

Back to [[CARLA Simulator Docs]] · results: [[Sim Testing]]

> [!warning] Uncommitted
> The working tree adds:
> - the `eating` scenario (`runner.py:57`);
> - hands off in CAPPED, so the assist can keep right (`runner.py:86-87`);
> - the keep-right phase in the event key and `keep_right_onset_s` in the summary (`runner.py:204`,
>   `:246`).

## Job

The headless scenario runner: a scripted driver, the fake Pi running the real fusion code, CARLA, no
window. It runs on simulation time, so results are repeatable and faster than real time. It writes one
JSON result per run (`sim/src/rtdms_sim/runner.py:1-10`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `Spec` | `runner.py:41-47` | `fake_pi` scenario, `seconds`, `weave_from_s`, `traffic`, `weather`, `alongside_at_s` |
| `RUNNER_SCENARIOS` | `runner.py:50-67` | 13 scenarios (table below) |
| `LAPSE_CYCLE_S, LAPSE_S` | `runner.py:68` | 6.0 s cycle, 3.0 s hands slack: drowsy weaving |
| `ScriptedDriver` | `runner.py:71-104` | lane-keeping "human" whose hands follow the fake driver |
| `Result` | `runner.py:107-111` | `scenario`, `seed_spawn`, `events`, `summary` |
| `run(scenario, sim, cruise_kmh, log_dir)` | `runner.py:114-274` | one scenario |
| `summarise_reports(reports)` | `runner.py:277-296` | peak driving scores over good-quality reports |
| `straightest_spawn(map, ahead_m)` | `runner.py:299-320` | highway spawn (inner lane, 4 lanes) with the least heading change ahead |
| `main(argv)` | `runner.py:327-362` | options and the run loop |

## Scenarios

| Name | Fake-Pi timeline | Seconds | Extra |
|---|---|---|---|
| `unresponsive` | `unresponsive` | 75 | — |
| `unresponsive_watch` | `unresponsive_watch` | 65 | — |
| `slump` | `slump` | 75 | — |
| `recover` | `recover` | 45 | — |
| `drowsy` | `drowsy` | 50 | — |
| `phone` | `phone` | 60 | — |
| `eating` | `eating` | 45 | uncommitted |
| `distracted` | `distracted` | 30 | — |
| `baseline` | `none` | 300 | 200 s alert driving builds the baseline |
| `weaving` | `none` | 300 | weave from 200 s |
| `weaving_drowsy_eyes` | `late_drowsy` | 300 | weave from 200 s |
| `unresponsive_traffic` | `unresponsive` | 100 | 60 cars, cars alongside at 18.1 s |
| `unresponsive_night_rain` | `unresponsive` | 75 | `HardRainNight` |

The timelines are in [[Module - fake_pi]].

## The scripted driver

`ScriptedDriver.input(awake, t)` (`runner.py:81-104`):
- **Eyes shut (`awake` false):** hands slack (steer 0), foot stays on the pedal. The car drifts like a
  sleeping driver's would.
- **Awake:** steers with `AutoDriver.lane_steer()` and undoes the pad shaping with `stick_for()`.
- **In CAPPED:** hands off (steer 0), so lane assist can keep right.
- **Weaving:** for 3 s of every 6 s, slack hands with a slight pull; then a sharp over-correction
  (×1.8).
- **Car in control and awake again:** a firm steer of 0.45. That is 0.3 after the 8 % deadzone, which
  is a takeover (`runner.py:97`).
- **Speed:** `speed_command()` toward `follow_speed(min(cruise, curve_speed))`.

## Inputs and outputs

- **In:** a `Sim` and a scenario name. The `PiBridge` gets lambdas, not HTTP (`runner.py:117-125`).
- **Out:** a `Result` JSON per scenario with `--out`, and per-tick CSVs with `--log`.

Summary keys (`runner.py:242-272`):
- `alert_onset_s`, `mode_onset_s`, `pullover_phase_onset_s`, `keep_right_onset_s`;
- `final_mode`, `final_speed_kmh`, `final_lanes_to_right`, `final_offset_from_lane_centre_m`,
  `final_lane_width_m`;
- `pullover_distance_m`, `distance_m`, `collisions`, `max_abs_lane_offset_awake_m`;
- `time_unresponsive_to_stopped_s`, `time_emergency_to_stopped_s`;
- `vehicle`, `stop_geo`, `traffic`, `weather`, `right_lane_blocked_s`.

## Commands

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.runner --all --quiet --out results\runs
```
```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.runner --scenario eating
```

Options: `--scenario` (default `unresponsive`), `--all`, `--spawn`, `--cruise-kmh` (100), `--map`
(`Town04_Opt`), `--out`, `--log`, `--quiet` (`runner.py:329-336`).

## Tests

It is the CARLA check itself; it has no unit tests. [[Module - report]] turns its JSON into PASS / FAIL.
