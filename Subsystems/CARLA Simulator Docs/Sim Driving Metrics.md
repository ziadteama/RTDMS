---
title: Sim Driving Metrics
tags:
  - sim
  - carla
  - metrics
  - fusion
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/driving_metrics.py
  - sim/src/rtdms_sim/drive.py
  - sim/src/rtdms_sim/bridge.py
  - pi/src/rtdms_pi/http_debug.py
  - pi/src/rtdms_pi/state.py
  - fusion/src/dms_fusion/__init__.py
---

# Sim Driving Metrics

Back to [[CARLA Simulator Docs]]. Code note: [[Module - driving_metrics]]. Why driving behaviour is a
fusion input: [[CARLA Driving Simulation Plan]] (option C, Phase 3 and 4) and
[[CARLA Simulator Build Record]] (Phase 3 and 4).

`DrivingMetrics` is pure (no CARLA). It takes one `Sample` per tick and, once a second, emits a
`VehicleReport`. Fusion decides what the numbers mean (`sim/src/rtdms_sim/driving_metrics.py:1-19`).

## The measures

| Measure | Report field | How it is computed | Where |
|---|---|---|---|
| SDLP | `sdlp_m` | standard deviation of the lane offset over the valid samples in the window | `driving_metrics.py:225` |
| SDLP ratio | `sdlp_ratio` | SDLP ÷ the driver's baseline SDLP | `driving_metrics.py:231` |
| Steering reversals | `reversals_per_min` | direction changes of at least `reversal_gap` from the last extremum, per minute of window time | `driving_metrics.py:85-108`, `:226` |
| Reversal ratio | `reversal_ratio` | reversals ÷ baseline reversals | `driving_metrics.py:233` |
| Line crossings | `line_crossings_per_min` | a wheel over a lane line (`abs(offset) > lane width / 2 − 0.95 m`), re-armed 0.35 m inside, intentional lane changes excluded | `driving_metrics.py:163-172`, `:234` |
| Minimum TLC | `min_tlc_s` | shortest time to line crossing from the lateral speed; capped at 99 s | `driving_metrics.py:246-259` |
| Speed SD | `speed_sd_kmh` | standard deviation of speed | `driving_metrics.py:236` |
| Quality | `quality` | `calibrating`, `insufficient` or `good` | `driving_metrics.py:203-210` |

The reversal counter follows Markkula & Engström 2006: local extrema of the steering signal
(`driving_metrics.py:7-8`). It counts the steering the driver asked for (`driver.steer`), not what
lane assist applied (`drive.py:386`).

## Configuration (`MetricsConfig`)

| Field | Value | Meaning | Line |
|---|---|---|---|
| `window_s` | 60.0 s | window of the driver's own driving | `driving_metrics.py:34` |
| `report_every_s` | 1.0 s | report rate | `driving_metrics.py:35` |
| `baseline_s` | 180.0 s | driving time that builds the baseline | `driving_metrics.py:36` |
| `min_speed_kmh` | 40.0 km/h | slower samples do not count | `driving_metrics.py:37` |
| `min_valid_fraction` | 0.6 | window must be 60 % full for `good` | `driving_metrics.py:38` |
| `reversal_gap` | 0.01 | normalised steer, ≈ 0.7° road wheel, ~10° steering wheel | `driving_metrics.py:39` |
| `car_half_width_m` | 0.95 m | wheel-on-line distance | `driving_metrics.py:40` |
| `line_rearm_m` | 0.35 m | hysteresis before the next crossing counts | `driving_metrics.py:41` |
| `lane_change_guard_s` | 3.0 s | samples this close to a lane change are dropped | `driving_metrics.py:42` |
| `sdlp_floor_m` | 0.05 m | floor for the baseline SDLP | `driving_metrics.py:43` |
| `MAX_TICK_S` | 0.2 s | a longer gap between ticks is a pause, not driving time | `driving_metrics.py:118` |

## Which samples count

Only "driver" samples: the driver is steering (not lane assist, not the car), at ≥ 40 km/h, not in
reverse (`driving_metrics.py:137-139`). `Drive` sets `driver_steering` to true only in NORMAL or
CAPPED with assist off (`drive.py:388`).

> [!info] The window pauses while the car steers
> The window is the last 60 s of *your own* driving, not of clock time. While lane assist, holding
> the lane or pulling over steers, the window pauses and the last verdict holds. Otherwise an alert
> raised by weaving would switch on lane assist, the assisted seconds would push the evidence out,
> the alert would drop, assist would switch off and the drowsy driver would drift again
> (`driving_metrics.py:111-117`).

Lane changes are detected as the offset jumping by more than half a lane width between ticks. CARLA's
road and lane ids change at every road segment, so they cannot be used (`driving_metrics.py:146-152`).
The crossing into a lane change is marked as intentional after the fact (`driving_metrics.py:155-158`).

## Baseline

The first 180 s of valid driving build a per-driver baseline (`driving_metrics.py:176-180`,
`:191-196`):
- baseline SDLP = `max(0.05, SD(offset))`;
- baseline reversals = `max(1.0, reversals per minute)`.

Until then, quality is `calibrating` and the HUD shows "driving: learning your baseline"
(`app.py:309-310`). A pad steers differently from a wheel, and people differ, so fusion uses ratios
to this baseline as well as absolute values (`driving_metrics.py:17-18`).

## How the numbers reach fusion

```mermaid
sequenceDiagram
  participant D as Drive.step (each tick)
  participant M as DrivingMetrics
  participant B as PiBridge
  participant Pi as Pi POST /vehicle
  participant S as RuntimeState
  participant F as fusion.decide
  D->>M: update(Sample)
  M-->>D: VehicleReport (once a second)
  D->>B: send_vehicle(report.to_json())
  B->>Pi: POST /vehicle on the next poll (newest only)
  Pi->>Pi: vehicle_report(): quality in a fixed set, numbers finite or null, crash bool
  Pi->>S: update_vehicle(report)
  S->>F: vehicle=report while fresh (3 s)
  F->>F: vehicle_signals(): only quality "good" counts
```

Sources:
- sending: `drive.py:392-393`, `bridge.py:115-122`, `bridge.py:133-140`
- Pi validation: `pi/src/rtdms_pi/http_debug.py:35-53`, `:123-135`
- freshness: `pi/src/rtdms_pi/state.py:94`, `:167`
- fusion: `fusion/src/dms_fusion/__init__.py:125-142`

### Fusion's vehicle thresholds (stubs)

`VehicleThresholds` (`fusion/src/dms_fusion/__init__.py:107-115`). The values are stubs derived from
the scripted driver and are not calibrated on real drives.

| Field | Value | Signal |
|---|---|---|
| `weave_sdlp_m` | 0.35 m | weaving if SDLP ≥ 0.35 m **and** SDLP ratio ≥ 2.5 |
| `weave_sdlp_ratio` | 2.5 | (same) |
| `weave_reversals_per_min` | 20.0 | or reversals ≥ 20 /min **and** reversal ratio ≥ 3.0 |
| `weave_reversal_ratio` | 3.0 | (same) |
| `departures_per_min` | 2.0 | lane departures if line crossings ≥ 2 /min |

What fusion does with them (`fusion/src/dms_fusion/__init__.py:68-79`):

| Signal | Camera says | Pattern | Reason |
|---|---|---|---|
| weaving | not drowsy | `repeated` | `vehicle weaving` |
| weaving | drowsy | `continuous` | `vehicle weaving` |
| departures | not distracted | `short_beep` | `lane departures` |
| departures | distracted | `repeated` | `lane departures` |

> [!warning] Not calibrated
> The thresholds must be calibrated on the volunteer sessions (`sim/README.md:238-239`,
> [[Open Items and Next Steps]]). The volunteer protocol is in `sim/README.md:192-200`.

## Measured in the runner

From `sim/results/scenario_results.md` (2 Dec, good-quality reports only):

| Scenario | Part | Max SDLP (m) | Max SDLP ratio | Max reversals/min | Max reversal ratio | Max line crossings/min |
|---|---|---|---|---|---|---|
| baseline | before weave | 0.255 | 1.551 | 7.004 | 1.051 | 0.0 |
| weaving | after weave | 0.265 | 1.613 | 24.013 | 3.602 | 2.001 |

Weaving tripped the reversal rule (24 /min, ratio 3.6), not the SDLP rule (ratio 1.6 < 2.5).

## Tests

`sim/tests/test_driving_metrics.py`: 10 tests (`:53-154`). They cover reversals, calibrating, steady
driving, weaving, intentional lane changes, road-segment changes, the paused window, clearing the
verdict, the 1 s report rate and the JSON shape. Fusion's vehicle rules are tested in
`fusion/tests/`.
