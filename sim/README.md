# sim — CARLA driver-in-the-loop simulator

The driver drives a CARLA car with a PlayStation pad while the real RTDMS hardware watches them;
later phases make the car react to the Pi's fusion decision and pull over on an emergency. Plan,
options and decisions: `Subsystems/CARLA Driving Simulation Plan.md`.

**Status: Phase 0** (drive with the pad, cockpit view, HUD). Runs on the laptop, never on the Pi.

## Setup (once)

CARLA 0.9.16 is at `D:\CARLA\CARLA_0.9.16`, and its Python 3.11 venv is `D:\CARLA\venv`.

```powershell
D:\CARLA\venv\Scripts\python.exe -m pip install -e "sim[dev]"
```

## Run

```powershell
Start-Process D:\CARLA\CARLA_0.9.16\CarlaUE4.exe -ArgumentList '-windowed','-ResX=800','-ResY=600','-prefernvidia','-quality-level=Low'
```

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app
```

Use `python -m`: Windows App Control blocks the generated `.exe` launchers. Options: `--map`
(default `Town04_Opt`, the highway loop), `--res 1920x1080`, `--hz 30`, `--spawn N`,
`--vehicle`. The CARLA server window only spectates; you drive in the `RTDMS driving sim` window.

| PlayStation pad | Keyboard | Action |
|---|---|---|
| Left stick | A / D | steer |
| R2 | W | throttle |
| L2 | S | brake |
| Cross | Q | toggle reverse |
| Triangle | C | cockpit / chase camera |
| Options | R | reset the car to the start |
| — | Esc | quit |

The pad is read through SDL's game-controller layer, so DualShock 4 and DualSense (USB or
Bluetooth) need no mapping. It can be plugged in while the sim runs. If Steam or DS4Windows is
running, it may expose a second virtual pad: close it if inputs double up.

## Steering feel (`controller.py`, `InputConfig`)

The stick goes through a deadzone (8 %), an expo curve (0.6), less lock at speed (full lock up to
20 km/h, 35 % at 110 km/h) and an 80 ms smoothing filter. These settings change lane-keeping
metrics, so record them with any session used for results.

## Test

```powershell
cd sim; D:\CARLA\venv\Scripts\python.exe -m pytest
```

The tests cover the pure input shaping and need no CARLA server.
