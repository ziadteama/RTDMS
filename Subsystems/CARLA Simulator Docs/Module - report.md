---
title: Module - report
tags:
  - sim
  - carla
  - module
  - testing
status: current
committed: false
module: sim/src/rtdms_sim/report.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/report.py
---

# Module - report

Back to [[CARLA Simulator Docs]] · format and results: [[Sim Outputs]], [[Sim Testing]]

> [!warning] Uncommitted
> The working tree adds the `eating` scenario and makes drowsy, eating and phone pass only if keep
> right reaches "in the rightmost lane" (`report.py:17-19`, `:38-43`).

## Job

A Markdown results table from the scenario runner's JSON files (`sim/src/rtdms_sim/report.py:1-5`).

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.report results\runs > results\scenario_results.md
```

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `EXPECTED` | `report.py:14-28` | what each scenario must show (printed in the table) |
| `check(name, summary)` | `report.py:31-54` | PASS / FAIL rules |
| `fmt_onsets(d)` | `report.py:57-60` | "pattern Ns" lists |
| `table(runs)` | `report.py:63-84` | the scenario table |
| `vehicle_table(runs)` | `report.py:87-104` | driving-metrics table (good-quality reports) |
| `main(argv)` | `report.py:107-127` | reads `*.json` from the directory, prints Markdown |

## PASS rules (`check`)

Every scenario needs no collisions (`report.py:33`). Then:

| Scenario | Also needs |
|---|---|
| `baseline` | alerts are only `none` |
| `distracted` | `short_beep`, final mode `normal` |
| `drowsy`, `eating` | `repeated`, `speed limited`, keep right reached `in the rightmost lane` |
| `phone` | `continuous`, `speed limited`, keep right reached `in the rightmost lane` |
| `recover` | `pulling over` happened, final mode `normal` |
| `unresponsive*`, `slump` | final mode `stopped`, 0 lanes to the right |
| `unresponsive_traffic` | also `right_lane_blocked_s > 0`: the traffic really was in the way |
| `weaving` | `repeated` and no `max` |
| `weaving_drowsy_eyes` | `continuous` |

## Tests

No unit tests.
