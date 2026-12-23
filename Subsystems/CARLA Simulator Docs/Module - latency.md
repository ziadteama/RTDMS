---
title: Module - latency
tags:
  - sim
  - carla
  - module
  - testing
status: current
committed: true
module: sim/src/rtdms_sim/latency.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/latency.py
---

# Module - latency

Back to [[CARLA Simulator Docs]] · results: [[Sim Testing]]

## Job

Link latency: how long after fusion changes its decision the sim sees it. It runs the fake Pi (the
real fusion code) as an HTTP server in real time on this machine. It flips the virtual driver between
states, and times when the sim's bridge reports the new decision. The bridge polls at 10 Hz over real
HTTP. Both ends share this machine's monotonic clock, so the numbers are exact. This is the
sim ↔ Pi link's share of the latency budget; the camera and fusion on the Pi add their own
(`sim/src/rtdms_sim/latency.py:1-11`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `measure(trials, period_s, runtime_port, camera_port)` | `latency.py:23-51` | fake Pi at 50 Hz, a `PiBridge`, alternate phone call on / off, time from the fusion change to the bridge seeing it |
| `main(argv)` | `latency.py:54-72` | prints median, p95, max, min |

## Constants

| Value | Meaning | Line |
|---|---|---|
| 50 Hz | fake Pi step rate in the test | `latency.py:25` |
| 8.0 s | deadline per trial | `latency.py:39` |
| 3.5 s | wait between flips, past the alert policy's 3 s hold | `latency.py:46` |
| `--trials` 20, `--period-s` 0.1, ports 18090 / 18080 | defaults | `latency.py:56-59` |

## Result

`sim/README.md:186-187`: median ~50 ms, p95 ~110 ms at 10 Hz polling.

> [!note] What this does not measure
> Pi and laptop clocks are not synchronised. For **eyes shut → alert → car reacts** on the real
> hardware, film the driver's face and the sim screen in one video (a phone at 60 fps) and count
> frames (`sim/README.md:186-190`).

## Tests

No unit tests.
