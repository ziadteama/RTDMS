---
title: Sim Run Modes
tags:
  - sim
  - carla
  - howto
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/start.ps1
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/fake_pi.py
  - sim/src/rtdms_sim/webcam_pi.py
---

# Sim Run Modes

Back to [[CARLA Simulator Docs]]. How to launch each mode: [[Sim Setup and Launch]].

The driving window always reads a "Pi" over HTTP, or reads nothing. Only the thing on the other end
of the HTTP link changes.

| Mode | Launch | Who decides the alert | Where the eyes come from | Driving reports go to |
|---|---|---|---|---|
| Real Pi | `.\sim\start.ps1 -Pi <address>` or `app --pi <address>` | Pi runtime's fusion | Pi IR camera + Pi models | Pi `:8090/vehicle` |
| Webcam | `.\sim\start.ps1` (default) | `fake_pi` fusion inside `webcam_pi` | laptop webcam + real face model | `webcam_pi`'s fake Pi |
| Fake Pi | `.\sim\start.ps1 -FakePi` or `app --fake-pi [SCENARIO]` | `fake_pi` fusion in-process | F-keys or a timeline | in-process fake Pi |
| No DMS | `app` with no `--pi` / `--fake-pi` | nobody | none | nowhere |

Mode selection in code: `sim/src/rtdms_sim/app.py:363-383`. In `start.ps1`: `sim/start.ps1:58-69`.

## Real Pi

```powershell
.\sim\start.ps1 -Pi 100.113.107.122
```

- **Needs:** the Pi running its user service `rtdms-pi-user` with the camera and HTTP ports, reachable
  from the laptop. On 20 Dec that was over Tailscale. The README also gives `172.20.10.2` on the Pi's
  hotspot (`sim/README.md:32`).
- **Reads:** `http://<pi>:8090/alert` and `http://<pi>:8080/status` (`bridge.py:196-198`). The driver-cam
  panel reads `http://<pi>:8080/stream.mjpg` and posts `/calibrate` (`app.py:448-451`).
- **Sends:** a driving report to `http://<pi>:8090/vehicle` once a second, unless `--no-vehicle`
  (`app.py:374-379`), and `crash: true` on a hard collision.
- **Really exercises:**
  - the Pi's IR camera and models;
  - the Pi's fusion and alert policy;
  - the network link;
  - the Pi's `POST /vehicle` validation (`pi/src/rtdms_pi/http_debug.py:35-53`);
  - the crash emergency.
- **Does not exercise:** the Pi's buzzer. The laptop plays the buzzer patterns instead
  ([[Module - sound]]). The 20 Dec service ran with `--buzzer none`.

> [!warning] Tailscale on the laptop drops out
> On 17 Dec the laptop's Tailscale went to "NoState" three times. SSH and the sim could not reach the
> Pi. Starting the Tailscale app (`C:\Program Files\Tailscale\tailscale-ipn.exe`) brought it back
> without a login. See [[Sim Troubleshooting and Limits]].

The Pi's own setup and service are documented in [[Pi Runtime]] and [[Pi Setup Plan]]. The IR models
are in [[Distraction Subsystem]].

## Webcam mode

```powershell
.\sim\start.ps1
```

`start.ps1` starts `python -m rtdms_sim.webcam_pi --log <sessions\webcam_<time>.csv>` in the face venv,
then the app with `--pi 127.0.0.1 --driver-keys` (`sim/start.ps1:63-68`).

- **Needs:** `D:\CARLA\face-venv` with `models/face`, `fusion` and `sim` installed (mediapipe needs
  numpy 2; CARLA needs numpy 1, so they cannot share a venv: `sim/README.md:125-133`). It also needs a
  webcam; `--camera-index` picks it (`webcam_pi.py:90`).
- **Pipeline:** webcam → `dms_face` FacePipeline → `driver_changes()` → `FakePi` (real `dms_fusion`)
  → `:8090/alert`, `:8080/status`, `:8080/stream.mjpg` (`webcam_pi.py:1-11`).
- **First run** calibrates: 10 s eyes open looking at the road, then 3 s eyes closed. The profile is
  saved as `models/face/profiles/webcam.json` (`sim/README.md:142-143`).
- **Really exercises:**
  - the real face model on your real eyes;
  - the real fusion code and timings;
  - the sim's whole reaction chain.
- **Does not exercise:**
  - The Pi, the IR camera and the IR distraction models. Phone, texting, eating / drinking and the
    watch still come from the F-keys (F2, F3, F9, F7 / F8).
  - Your real eyes override F1 / F4 / F5 / F6 (`sim/README.md:145-146`).

> [!warning] Looking down reads as eyes closed
> In webcam mode, looking down at the keyboard can read as eyes closed (`sim/README.md:240`). A nod
> resets the face model's closure count. `ClosureHold` keeps a confirmed closure through flicker and
> a nod (`webcam_pi.py:42-68`).

## Fake Pi

```powershell
.\sim\start.ps1 -FakePi
```
```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --fake-pi unresponsive --scripted-driver
```

- **Needs:** `fusion` installed in the CARLA venv (`sim/README.md:22`).
- **How it works:** `FakePi` runs `EmergencyMonitor`, `decide`, `AlertPolicy` and `BreakReminder` from
  `dms_fusion` in-process. `serve()` exposes them on `127.0.0.1:8090` and `:8080`
  (`app.py:363-369`, `fake_pi.py:1-10`).
- **The virtual driver** is a `Driver` dataclass (`fake_pi.py:40-50`). You change it with the F-keys
  ([[Sim Controls]]), or a named scenario plays a timeline (`fake_pi.py:56-74`).
- **Scripted driver:** `--scripted-driver` puts the runner's `ScriptedDriver` on the wheel. It shuts
  its eyes when the fake driver does (`app.py:149-154`, `app.py:428-432`).
- **Really exercises:** the real fusion timings, for example eyes shut → MAX at 8 s → EMERGENCY 10 s or
  20 s later, and the sim's whole reaction chain.
- **Does not exercise:**
  - any camera or model;
  - the network to the Pi;
  - the Pi's own input mapping (`pi/src/rtdms_pi/sources.py`).

Scenarios available to `--fake-pi`: `none`, `unresponsive`, `unresponsive_watch`, `slump`, `recover`,
`drowsy`, `distracted`, `phone`, `eating`, `late_drowsy` (`fake_pi.py:56-74`). Their timelines are
in [[Module - fake_pi]].

## Headless runner

Not a window mode, but it uses the same `Drive.step()`. It drives a scripted driver against an
in-process fake Pi on simulation time. There is no HTTP: the bridge `fetch` and `send` are lambdas
(`runner.py:117-125`). See [[Module - runner]] and [[Sim Testing]].

## Separate fake Pi process

`python -m rtdms_sim.fake_pi --scenario <name>` serves the fake Pi on its own (`fake_pi.py:279-323`).
Start the app with `--pi 127.0.0.1 --driver-keys`; the F-keys then go to `POST /driver`
(`app.py:380-381`).
