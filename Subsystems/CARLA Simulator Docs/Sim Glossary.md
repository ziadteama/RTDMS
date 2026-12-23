---
title: Sim Glossary
tags:
  - sim
  - carla
  - glossary
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/bridge.py
  - sim/src/rtdms_sim/reactions.py
  - sim/src/rtdms_sim/pullover.py
  - sim/src/rtdms_sim/driving_metrics.py
  - fusion/src/dms_fusion/__init__.py
  - fusion/src/dms_fusion/emergency.py
---

# Sim Glossary

Back to [[CARLA Simulator Docs]]

## Alert levels (fusion `AlertPattern`)

| Level | Rank | Buzzer (laptop copy) | Typical cause | Car |
|---|---|---|---|---|
| `none` | 0 | — | — | NORMAL |
| `short_beep` | 1 | 800 Hz 0.25 s every 3 s | looking away, lane departures, break reminder | NORMAL (warning only) |
| `repeated` | 2 | 800 Hz 0.25 s on / 0.25 s off | drowsy, eating / drinking, weaving | CAPPED 80 km/h, keep right |
| `continuous` | 3 | 1200 Hz continuous | phone call / texting, drowsy + weaving | CAPPED 60 km/h, keep right |
| `max` | 4 | 1200 / 1800 Hz alternating every 0.15 s | driver not responding (eyes shut 8 s), crash | PULLOVER |

Ranks: `bridge.py:18`. Buzzer: `sound.py:27-32`. Causes: `fusion/src/dms_fusion/__init__.py:40-102`.

## Terms

| Term | Meaning | Where |
|---|---|---|
| **EMERGENCY** | Fusion's `emergency` flag on a `max` alert. `"unresponsive"`: eyes still shut 10 s (watch) or 20 s (no watch) after the 8 s trigger. `"crash"`: a fresh vehicle report with `crash: true`. The phone starts the SOS on it. | `fusion/src/dms_fusion/__init__.py:89-102`, `fusion/src/dms_fusion/emergency.py:27-31` |
| **Episode** | Fusion's alert episode number. The sim latches a takeover to it, so the same episode cannot take control twice. | `bridge.py:30`, `reactions.py:96-102` |
| **Takeover** | Eyes open + `abs(stick) >= 0.3` (after the deadzone) held 0.4 s: the car hands back control. | `reactions.py:121-136` |
| **Latch** | After a takeover, the episode that caused it is ignored until it changes or drops below `max`. | `reactions.py:96-102` |
| **CAPPED** | Mode "speed limited": the cap, lane assist when hands are off, keep right. | `reactions.py:45`, `:140-147` |
| **WAITING** | Mode "holding lane" at 50 km/h with hazards. Only with `pull_over_on_max=False` (the first ladder). | `reactions.py:46`, `:59-60` |
| **PULLOVER** | Mode "pulling over": the minimal-risk manoeuvre to a stop in the rightmost lane. | `reactions.py:47`, `pullover.py:1-5` |
| **STOPPED** | Mode "stopped": brake, hand brake, hazards. | `reactions.py:48`, `drive.py:351` |
| **Keep right** | In CAPPED, hands off: signal, move one lane at a time to the rightmost lane, hold it. | `pullover.py:166-217` |
| **Lane assist** | In CAPPED, with `abs(stick) < 0.15`, the car steers to hold the lane. | `drive.py:66`, `:365-367` |
| **Hands off** | `abs(stick) < 0.15` after the 0.08 deadzone. | `drive.py:66` |
| **Minimal-risk manoeuvre** | The pull-over: signal, change lanes right, move to the lane edge, brake at 2 m/s². | `pullover.py:1-5` |
| **SDLP** | Standard deviation of lateral position: how much the car wobbles in its lane, in metres, over the last 60 s of your own driving. | `driving_metrics.py:6` |
| **SDLP ratio** | SDLP ÷ your baseline SDLP. | `driving_metrics.py:231` |
| **Steering reversal** | A steering direction change of at least 0.01 (normalised) from the last extremum. Counted per minute. | `driving_metrics.py:7-8`, `:85-108` |
| **Line crossing** | A wheel over a lane line, intentional lane changes excluded. | `driving_metrics.py:9-10` |
| **TLC** | Time to line crossing: how soon the car would reach the lane line at its current sideways speed. | `driving_metrics.py:11`, `:246-259` |
| **Baseline** | Your first 180 s of valid driving; ratios compare against it. Quality `calibrating` until then. | `driving_metrics.py:36`, `:191-196` |
| **Vehicle report** | The once-a-second driving report posted to `POST /vehicle`. | `driving_metrics.py:59-74` |
| **Quality** | `calibrating`, `insufficient` or `good`; fusion uses `good` only. | `driving_metrics.py:203-210`, `fusion/src/dms_fusion/__init__.py:128` |
| **Weaving** | Fusion's vehicle signal: SDLP ≥ 0.35 m and ratio ≥ 2.5, or reversals ≥ 20 /min and ratio ≥ 3.0. | `fusion/src/dms_fusion/__init__.py:107-142` |
| **PERCLOS** | Percentage of eye closure over time; a face-model drowsiness measure, computed on the Pi or webcam side, not in the sim. The Pi's camera page shows it. | [[Face Subsystem]] |
| **Closure (`closure_ms`)** | How long the eyes have been shut now; 0 = open. The sim's driver cam shows it up to 8000 ms. | `bridge.py:59-70`, `camera_view.py:37` |
| **Stale** | A Pi reading older than 1.0 s: the bridge reports offline. | `bridge.py:93` |
| **Fake Pi** | The real fusion code with a virtual driver, served on the Pi's ports. | [[Module - fake_pi]] |
| **Scripted driver** | The runner's lane-keeping robot driver. | [[Module - runner]] |
| **Hero** | CARLA `role_name` of the driven car. | `drive.py:132` |
| **Moment** | A marked crash or manual save for the dash cam: sim time, label, wall time. | `replay_clips.py:28-31` |
| **Sync mode** | CARLA steps only when the client ticks, at `1 / hz` s. | `drive.py:121-123` |
| **Town04** | The CARLA map used: a highway loop (`Town04_Opt`). | `app.py:102` |
| **D52** | The 16 Dec decision: eating / drinking alerts and keep right. | [[Project Log 2026-11]] |
