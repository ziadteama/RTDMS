---
title: CARLA Simulator Docs
tags:
  - sim
  - carla
  - moc
status: current
updated: 2026-12-22
source_files:
  - sim/
aliases:
  - Sim docs
  - CARLA sim docs
---

# CARLA Simulator Docs

Reference documentation for the CARLA driving simulator in `sim/`. The notes describe the code in the
working tree on 20 Dec 2026. Every fact cites a file and a line.

> [!warning] Parts of this are not committed yet
> On 20 Dec the working tree on branch `app/crash-alarm` has uncommitted sim changes: 12 modified
> modules, `start.ps1`, `README.md` and 2 tests, plus 3 new modules (`explain.py`, `replay_clips.py`,
> `sound.py`) and 2 new tests. The notes mark each of these with an "Uncommitted" callout. The rest
> matches the last commit, `0fa0d3a`.

> [!info] What these notes are not
> - The plan, the options and the user's decisions are in [[CARLA Driving Simulation Plan]].
> - The full build history is in [[CARLA Simulator Build Record]].
>
> These notes link to both and do not repeat them.

## Start here

| Note | What it covers |
|---|---|
| [[Sim Overview]] | What the sim is for, what it proves, and how it fits with the Pi, fusion, the app and the relay |
| [[Sim Architecture]] | Component diagram, per-tick data flow, alert → car sequence, crash → dash cam → SOS sequence |
| [[Sim Run Modes]] | Real Pi, `--fake-pi` and webcam mode: what each needs and what it really tests |
| [[Sim Setup and Launch]] | CARLA 0.9.16, the two venvs, every `start.ps1` parameter, every `app` option, App Control |
| [[Sim Controls]] | PlayStation pad and keyboard mapping, fake-Pi F-keys |
| [[Sim Car Reactions and Escalation]] | Speed caps, keep right, lane assist, pull-over, SOS: every threshold with file:line |
| [[Sim Driving Metrics]] | SDLP, steering reversals, line crossings, TLC, baseline, how they reach fusion |
| [[Sim Outputs]] | `results/`, `sessions/`, dash cam clips on `D:`, report format, logs, voice cache |
| [[Sim Testing]] | Unit tests per file, the headless CARLA scenarios and their results |
| [[Sim Troubleshooting and Limits]] | Known problems, limits, and what to do |
| [[Sim Glossary]] | SDLP, PERCLOS, alert levels, EMERGENCY, modes, phases |

## Modules

One note per module in `sim/src/rtdms_sim/`.

| Module | Job | Committed? |
|---|---|---|
| [[Module - app]] | The driving window: input, HUD, sound, dash cam, main loop | uncommitted changes |
| [[Module - runner]] | Headless scenario runner with a scripted driver | uncommitted changes |
| [[Module - drive]] | One tick: Pi → reaction → control → CARLA → metrics → log | uncommitted changes |
| [[Module - controller]] | Pad / keyboard shaping: deadzone, expo, speed lock, filter | committed |
| [[Module - bridge]] | Reads the Pi (`/alert`, camera `/status`), posts `/vehicle` | committed |
| [[Module - reactions]] | Pure state machine: alert → car mode, takeover, latching | uncommitted changes |
| [[Module - pullover]] | Pure pull-over planner, keep-right mover, Stanley steering | uncommitted changes |
| [[Module - autodrive]] | CARLA lane geometry, right-lane gap check, car following, lights | committed |
| [[Module - driving_metrics]] | Pure SDLP / reversals / line crossings / TLC with baseline | committed |
| [[Module - dashcam]] | Driver-camera ring buffer, AVI writer, stamp | uncommitted changes |
| [[Module - replay_clips]] | Front / rear road clips rendered from the CARLA recorder | **new, uncommitted** |
| [[Module - camera_view]] | Driver-cam panel: MJPEG reader, what the monitor sees, Calibrate / Reset | uncommitted changes |
| [[Module - hud]] | Gauge and warning lights, what the car is doing, warnings, subtitle | uncommitted changes |
| [[Module - phone]] | The Sahi app in the window: your phone over USB, or its web build without a phone | uncommitted, new |
| [[Module - sound]] | Buzzer patterns and spoken lines on the laptop speakers | **new, uncommitted** |
| [[Module - explain]] | Pure: what to show and say, and when | **new, uncommitted** |
| [[Module - report]] | Markdown results table from runner JSON | uncommitted changes |
| [[Module - log]] | Per-tick CSV session log | uncommitted changes |
| [[Module - latency]] | Fusion → sim link latency measurement | committed |
| [[Module - fake_pi]] | Virtual driver through the real fusion code, on the Pi's ports | uncommitted changes |
| [[Module - webcam_pi]] | Laptop webcam → real face model → fake Pi | uncommitted changes |
| [[Module - world_extras]] | Traffic, weather, GPS, collisions, leftover cleanup | committed |

`sim/src/rtdms_sim/__init__.py` is one line and holds no code.

## All notes as a table

![[CARLA Simulator Docs.base]]

## Related vault notes

- [[CARLA Driving Simulation Plan]]: plan, options, decisions, results
- [[CARLA Simulator Build Record]]: build history, 30 Nov – 2 Dec and later
- [[Pi Runtime]]: the Pi side the sim talks to (`/alert`, `POST /vehicle`)
- [[Distraction Subsystem]]: the IR pipeline behind phone call / texting / eating or drinking
- [[Face Subsystem]]: the face model used in webcam mode
- [[Phone-Pi Link]]: the phone side of the crash SOS
- [[Open Items and Next Steps]]: open sim items
- [[Project Log 2026-11]]: decisions D28 and D52 (eating / drinking, keep right)
