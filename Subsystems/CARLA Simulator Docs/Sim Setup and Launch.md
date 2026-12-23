---
title: Sim Setup and Launch
tags:
  - sim
  - carla
  - howto
  - setup
status: current
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/start.ps1
  - sim/pyproject.toml
  - sim/README.md
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/runner.py
  - sim/src/rtdms_sim/fake_pi.py
  - sim/src/rtdms_sim/webcam_pi.py
---

# Sim Setup and Launch

Back to [[CARLA Simulator Docs]]. Which mode to pick: [[Sim Run Modes]].

> [!warning] Uncommitted
> The `start.ps1` in the working tree (20 Dec) differs from the last commit. It closes the driving
> window first so crash road clips can be rendered (`sim/start.ps1:33-48`). The `--no-sound` option
> is also new (`app.py:176-178`).

## What is installed where

| Item | Path | Source |
|---|---|---|
| CARLA 0.9.16 (UE4) | `D:\CARLA\CARLA_0.9.16\CarlaUE4.exe` | `sim/start.ps1:29`, `sim/README.md:16` |
| Sim venv, Python 3.11 | `D:\CARLA\venv` | `sim/start.ps1:30` |
| Face venv, for webcam mode | `D:\CARLA\face-venv` | `sim/start.ps1:31`, `sim/README.md:125-133` |
| Package | `rtdms-sim` 0.1.0, Python `>=3.11,<3.13` | `sim/pyproject.toml:5-9` |
| Runtime dependencies | `carla==0.9.16`, `numpy<2`, `pygame>=2.5,<3` | `sim/pyproject.toml:10` |
| Dev dependencies | `pytest>=8.3,<9`, `ruff` | `sim/pyproject.toml:13` |

Install once (`sim/README.md:19`):

```powershell
D:\CARLA\venv\Scripts\python.exe -m pip install -e fusion -e "sim[dev]"
```

`fusion` is only needed for the fake Pi, which runs the real fusion code (`sim/README.md:22`).

Face venv, made once (`sim/README.md:129-133`):

```powershell
py -3.11 -m venv D:\CARLA\face-venv
```
```powershell
D:\CARLA\face-venv\Scripts\python.exe -m pip install -e models\face -e fusion
```
```powershell
D:\CARLA\face-venv\Scripts\python.exe -m pip install --no-deps -e sim
```

> [!info] Why `python -m rtdms_sim.app` and not an `.exe`
> Windows App Control on this laptop blocks the venv's `.exe` console-script launchers. Always run
> modules with `python -m` (`sim/README.md:62-63`). `start.ps1` already does this (`sim/start.ps1:87`).

> [!info] UE4, not UE5
> Decision D36: CARLA 0.9.16, not CARLA 1.0 (UE5). The reason: 1.0 wants 16 GB+ of video memory,
> and the laptop's RTX 4060 has 8 GB ([[Project Log 2026-11]], [[CARLA Simulator Build Record]] §3.1).

> [!question] A later UE5 trial is not in the vault
> The vault notes do not record whether UE5 was tried again later, or why it was dropped.

## `start.ps1`: one command for everything

`sim/start.ps1` starts the CARLA server, then the webcam Pi or nothing, then the driving window.

| Parameter | Type / values | Default | What it does | Line |
|---|---|---|---|---|
| `-Quality` | `Low` or `Epic` | `Epic` | CARLA `-quality-level` | `start.ps1:16`, `:54` |
| `-Traffic` | int | `40` | `--traffic N` autopilot cars | `start.ps1:17`, `:57` |
| `-Weather` | CARLA preset name, or our `ClearAfternoon` | `ClearAfternoon` | `--weather` | `start.ps1:18`, `:79` |
| `-Windowed` | switch | off | `--res 1600x900` instead of `--fullscreen` | `start.ps1:19`, `:80` |
| `-FakePi` | switch | off | `--fake-pi` (F-keys play the driver) | `start.ps1:20`, `:61-62` |
| `-Pi` | address | none | `--pi <address>` (the real Pi) | `start.ps1:21`, `:58-60` |
| `-Phone` | switch | off | `--phone`: the driver's phone in the window, over USB ([[Module - phone]]) | `start.ps1:22`, `:70` |
| `-PhoneDemo` | switch | off | builds the app's web version, then `--phone demo`: the Sahi app with no phone ([[Module - phone]]) | `start.ps1:23`, `:70-78` |
| `-Stop` | switch | off | close everything and return | `start.ps1:24`, `:49` |

With neither `-Pi` nor `-FakePi`, it starts webcam mode (`start.ps1:63-68`).

What it does, in order:

1. **Stop-Sim** (`start.ps1:33-48`). It closes the `RTDMS driving sim` window like Esc, and waits up to
   180 s so the window can render any crash's road clips while CARLA is still up. Then it kills
   leftover `rtdms_sim.app` / `rtdms_sim.webcam_pi` processes and every `CarlaUE4*` process.
2. Starts CARLA off screen: `-RenderOffScreen -prefernvidia -quality-level=<Quality>`
   (`start.ps1:54`). The server only spectates, so the GPU goes to the driving view (`start.ps1:53`).
3. Builds the app arguments (`start.ps1:57-80`). In webcam mode it starts `webcam_pi` with a CSV log
   in `sim\sessions\webcam_<yyyyMMdd_HHmmss>.csv`.
4. Waits up to 90 × 2 s for port 2000, then 10 s more, because the port opens before the world is
   ready (`start.ps1:82-86`).
5. Starts `python -m rtdms_sim.app <args>` in `sim\` (`start.ps1:87`).

Examples (`sim/start.ps1:5-13`):

```powershell
.\sim\start.ps1
```
```powershell
.\sim\start.ps1 -Quality Low -Windowed
```
```powershell
.\sim\start.ps1 -Pi 100.113.107.122
```
```powershell
.\sim\start.ps1 -Stop
```

> [!note] One session at a time
> The fake Pi ports and the CARLA world are shared, so `start.ps1` always stops the old session first
> (`start.ps1:50`).

## By hand

Start the server, then the sim from `sim\` (`sim/README.md:62-74`):

```powershell
Start-Process D:\CARLA\CARLA_0.9.16\CarlaUE4.exe -ArgumentList '-windowed','-ResX=800','-ResY=600','-prefernvidia','-quality-level=Low'
```
```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --pi <pi-ip>
```

## `python -m rtdms_sim.app` options

From `parse_args()` (`sim/src/rtdms_sim/app.py:98-221`).

| Option | Default | Meaning |
|---|---|---|
| `--host` | `localhost` | CARLA server host |
| `--port` | `2000` | CARLA server port |
| `--map` | `Town04_Opt` | map (Town04 = highway loop) |
| `--res` | `1280x720` | window size |
| `--fullscreen` | off | full screen at the desktop size |
| `--no-cam` | off | hide the driver-cam panel |
| `--hz` | `30` | simulation and display rate |
| `--spawn` | first inner lane of a 4-lane carriageway | spawn point index (`drive.py:83-91`) |
| `--vehicle` | `vehicle.tesla.model3` | car blueprint |
| `--frames` | `0` | quit after N frames (0 = run until Esc) |
| `--screenshot` | none | save the last frame here (with `--frames`) |
| `--pi` | none | Pi address: reads `:8090/alert` and `:8080/status` |
| `--alert-url` | none | override the fusion `/alert` URL |
| `--camera-url` | none | override the camera `/status` URL |
| `--fake-pi [SCENARIO]` | off; bare flag = `none` | in-process fake Pi; F-keys play the driver |
| `--driver-keys` | off | send F-key driver changes to a separately started fake Pi |
| `--traffic N` | `0` | N autopilot cars (Traffic Manager) |
| `--weather` | none | CARLA weather preset, for example `ClearNight` |
| `--record FILE` | none | keep a CARLA recorder file (absolute path on the CARLA machine) |
| `--break-after-s` | `7200` | fake Pi: drive time before the break reminder |
| `--scripted-driver` | off | with `--fake-pi`: the runner's scripted driver drives |
| `--no-vehicle` | off | do not send driving reports (`POST /vehicle`) |
| `--log [DIR]` | off; bare flag = `sim/sessions` | log every tick to CSV from the start |
| `--dashcam DIR` | `D:/RTDMS-dashcam` | dash cam folder |
| `--no-dashcam` | off | no dash cam |
| `--no-sound` | off | no buzzer or voice on the laptop speakers |
| `--phone [usb\|demo]` | off; bare flag = `usb` | the driver's phone in the window: real over USB, or the app's web build ([[Module - phone]]) |

`--scripted-driver` without `--fake-pi` is an error (`app.py:189-190`).

> [!note] `start.ps1 -Traffic` default differs from the app default
> `start.ps1` passes `--traffic 40` (`start.ps1:17`). The app's own default is `0` (`app.py:130-136`).

## Other entry points

| Command | Options | Note |
|---|---|---|
| `python -m rtdms_sim.runner` | `--scenario` (default `unresponsive`), `--all`, `--spawn`, `--cruise-kmh` (100), `--map` (`Town04_Opt`), `--out DIR`, `--log DIR`, `--quiet` (`runner.py:329-336`) | [[Module - runner]] |
| `python -m rtdms_sim.report <dir>` | prints Markdown | [[Module - report]] |
| `python -m rtdms_sim.latency` | `--trials` (20), `--period-s` (0.1), `--runtime-port` (18090), `--camera-port` (18080) (`latency.py:56-60`) | [[Module - latency]] |
| `python -m rtdms_sim.fake_pi` | `--scenario`, `--timeline FILE`, `--host`, `--runtime-port` (8090), `--camera-port` (8080) (`fake_pi.py:281-286`) | [[Module - fake_pi]] |
| `python -m rtdms_sim.webcam_pi` (face venv) | `--camera-index` (0), `--profile` (`webcam`), `--calibrate`, `--host`, `--runtime-port`, `--camera-port`, `--break-after-s`, `--no-window`, `--log` (`webcam_pi.py:90-98`) | [[Module - webcam_pi]] |
