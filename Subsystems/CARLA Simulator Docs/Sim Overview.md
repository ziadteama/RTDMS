---
title: Sim Overview
tags:
  - sim
  - carla
  - overview
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/README.md
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/reactions.py
  - fusion/src/dms_fusion/__init__.py
  - contracts/pi-link/CONTRACT.md
---

# Sim Overview

Back to [[CARLA Simulator Docs]].

## What it is

A driver-in-the-loop simulator on the laptop. You drive a CARLA car with a PlayStation pad, or the
keyboard, while the RTDMS driver monitor watches you. The monitor can be the real Pi, a fake Pi
running the real fusion code, or the laptop webcam running the real face model. The car then reacts
to the monitor's alert (`sim/README.md:3-8`, `sim/src/rtdms_sim/app.py:1-20`).

It runs on the laptop, never on the Pi (`sim/README.md:12`).

## What it is for

The project cannot put a drowsy driver on a real road. The sim gives three things instead:

1. **The reaction chain end to end.** Eyes shut or phone in hand → the Pi's fusion decision → the
   car limits its speed, keeps right, or pulls over and stops. This uses the same `/alert` feed the
   phone app reads ([[Sim Car Reactions and Escalation]]).
2. **A third input to fusion.** Your own driving (lane wobble, steering reversals, line crossings)
   is measured and posted to the Pi as `POST /vehicle`. Fusion can alert on it alone, and it
   escalates when the camera agrees ([[Sim Driving Metrics]], `fusion/src/dms_fusion/__init__.py:68-79`).
3. **A crash source for the SOS.** A hard collision in CARLA reaches the Pi as `crash: true`. The Pi
   raises `emergency: "crash"` and the phone starts its crash SOS (`contracts/pi-link/CONTRACT.md:157`).

> [!note] The sim is a demo and test bench, not the car
> Driving in a sim is not driving a car. Use it for the reaction chain and for relative changes,
> not for absolute road accuracy. A pad steers differently from a wheel, which is why every driver
> gets a baseline (`sim/README.md:234-235`).

## How it fits with the rest of RTDMS

```mermaid
graph LR
  Cam["Pi IR camera<br/>(or laptop webcam)"] --> Models["Face + distraction models<br/>(Pi or webcam_pi)"]
  Models --> Fusion["fusion.decide()<br/>(Pi runtime or fake_pi)"]
  Fusion -->|"GET :8090/alert"| Sim["CARLA sim<br/>(this laptop)"]
  Models -->|"GET :8080/status, /stream.mjpg"| Sim
  Sim -->|"POST :8090/vehicle<br/>(driving report, crash)"| Fusion
  Fusion -->|"BLE alert<br/>emergency: unresponsive / crash"| App["Sahi phone app"]
  App -->|"crash SOS"| Relay["WhatsApp SOS relay"]
  App -->|"SMS"| Contacts["Emergency contacts"]
```

| Part | What the sim uses from it | Note |
|---|---|---|
| Pi runtime (`pi/`) | `GET :8090/alert` (fusion decision), `POST :8090/vehicle` (driving report), camera `:8080/status`, `/stream.mjpg`, `POST /calibrate` | [[Pi Runtime]] |
| Fusion (`fusion/`) | `decide()`: the alert pattern, reasons, `emergency`; `vehicle_signals()` for weaving | [[Module - fake_pi]] runs it in-process |
| Distraction models (`models/distraction/`) | Phone call, texting and eating / drinking flags, through fusion | [[Distraction Subsystem]] |
| Face model (`models/face/`) | Eyes closed, drowsy, looking away; used directly in webcam mode | [[Face Subsystem]] |
| Phone app (`app/`) | Nothing directly. The app reads the same alert over BLE and starts the SOS on `emergency` | [[Mobile App]], [[Phone-Pi Link]] |
| SOS relay (`relay/`) | Nothing directly. The app sends the crash SOS through it | [[WhatsApp SOS Relay]] |

## What it proves (and what it does not)

| Claim | Evidence | Note |
|---|---|---|
| The car's reactions follow the fusion ladder | 92 unit tests, headless CARLA scenarios | [[Sim Testing]] |
| Eyes shut 8 s → pull-over → stopped in the rightmost lane | `unresponsive*` and `slump` scenarios | [[Sim Testing]] |
| Drowsy / eating / phone → keep right at 80 / 60 km/h | 16 Dec runner: drowsy, eating, phone reach "in the rightmost lane" | [[Project Log 2026-11]] (16 Dec entry) |
| Sim ↔ fusion link latency | `rtdms_sim.latency`: median ~50 ms, p95 ~110 ms at 10 Hz polling | `sim/README.md:186-187` |
| It works against the real Pi IR camera | 2 Dec first drive against the real Pi; 16 Dec recorded eat / drink clip through the Pi's IR pipeline | [[CARLA Simulator Build Record]] §16.7, [[Project Log 2026-11]] |

> [!question] Not proven yet
> - The full chain with a real person in front of the Pi camera, the real watch and the buzzer.
> - Vehicle thresholds calibrated on real volunteer sessions. They are stubs derived from the
>   scripted driver (`fusion/src/dms_fusion/__init__.py:107-115`).
> - Crash SOS end to end on the phone. It is built and unit-tested, but needs the new app JS on the
>   phone and a BLE link ([[Open Items and Next Steps]]).

## Privacy

The session log stores no images and no biometrics beyond what the car needs: alert pattern and
eyes open yes / no (`sim/src/rtdms_sim/log.py:1-5`). Dash cam clips are video of the simulated road
and of the driver camera stream. They are written only on a crash or when you press **V**
([[Sim Outputs]]).

> [!warning] Driver-camera clips contain the driver's face
> The `_driver.avi` clip is the driver camera's own JPEG stream (`sim/src/rtdms_sim/app.py:467-468`).
> That is video of a person, saved to `D:\RTDMS-dashcam`. Treat it under the project's consent
> rule and delete it when it is no longer needed.
