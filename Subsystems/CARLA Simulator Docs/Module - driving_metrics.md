---
title: Module - driving_metrics
tags:
  - sim
  - carla
  - module
  - metrics
status: current
committed: true
module: sim/src/rtdms_sim/driving_metrics.py
tests:
  - sim/tests/test_driving_metrics.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/driving_metrics.py
  - sim/tests/test_driving_metrics.py
---

# Module - driving_metrics

Back to [[CARLA Simulator Docs]] · the maths and how fusion uses it: [[Sim Driving Metrics]]

## Job

Driving-behaviour measures of drowsiness and inattention, from steering and lane position. Pure: no
CARLA (`sim/src/rtdms_sim/driving_metrics.py:1-19`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `MetricsConfig` | `driving_metrics.py:33-43` | window, rates, baseline, gates, geometry |
| `Sample` | `driving_metrics.py:47-55` | `t`, `offset_m`, `lane_key`, `lane_width_m`, `steer`, `speed_kmh`, `driver_steering`, `reverse` |
| `VehicleReport` | `driving_metrics.py:59-74` | the report; `to_json()` rounds and makes it plain |
| `_sd(xs)` | `driving_metrics.py:77-82` | standard deviation |
| `count_reversals(steer, gap)` | `driving_metrics.py:85-108` | direction changes of at least `gap` from the last extremum |
| `DrivingMetrics.update(sample)` | `driving_metrics.py:141-189` | feed one tick; a report once per `report_every_s` |
| `DrivingMetrics._finish_baseline()` | `driving_metrics.py:191-196` | baseline SDLP and reversals |
| `DrivingMetrics._make_report(now)` | `driving_metrics.py:198-239` | quality and scores |
| `DrivingMetrics._outside_lane_changes(s)` | `driving_metrics.py:241-244` | drop samples within 3 s of a lane change |
| `DrivingMetrics._min_tlc(valid)` | `driving_metrics.py:246-259` | time to line crossing |

## Inputs and outputs

- **In:** one `Sample` per tick from [[Module - drive]] (`drive.py:380-390`).
- **Out:** a `VehicleReport` once a second → [[Module - bridge]] `send_vehicle()` → Pi `POST /vehicle`.
  The same report goes into the session log as `v_*` columns ([[Module - log]]).

## Constants

All in `MetricsConfig` (`driving_metrics.py:34-43`) and `MAX_TICK_S` (`:118`). The table is in
[[Sim Driving Metrics]].

## Tests

`sim/tests/test_driving_metrics.py`, 10 tests:
- reversals (`:53`)
- calibrating (`:60`)
- steady driving (`:68`)
- weaving (`:80`)
- intentional lane change (`:93`)
- road-segment change (`:111`)
- paused window (`:119`)
- clearing after weaving (`:131`)
- report rate (`:141`)
- JSON (`:154`)
