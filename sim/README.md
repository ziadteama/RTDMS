# sim — CARLA driver-in-the-loop simulator

You drive a CARLA car with a PlayStation pad while the real RTDMS hardware watches you. The Pi's
fusion decision drives the car: on drowsiness, eating / drinking or phone use it limits the speed,
moves to the rightmost lane and holds it with lane-keep assist; looking away gets a buzzer and a
spoken "please look at the road"; when you stop responding (eyes shut 8 s) it pulls over into the rightmost lane and stops, and the
SOS goes out on the emergency. Your own driving (lane wobble, steering) is measured and sent back to the Pi as a
third input to fusion.

Plan, options, decisions and results: `Subsystems/CARLA Driving Simulation Plan.md`.
Latest results: [results/scenario_results.md](results/scenario_results.md).
Runs on the laptop, never on the Pi.

## Setup (once)

CARLA 0.9.16 is at `D:\CARLA\CARLA_0.9.16`; its Python 3.11 venv is `D:\CARLA\venv`.

```powershell
D:\CARLA\venv\Scripts\python.exe -m pip install -e fusion -e "sim[dev]"
```

(`fusion` is only needed for the fake Pi, which runs the real fusion code.)

## Run

One command starts everything (CARLA off screen at Epic quality, the webcam Pi, the driving
window full screen, clear afternoon, 40 cars); about 29 fps at 1920×1080 on the RTX 4060 laptop:

```powershell
.\sim\start.ps1                            # -Weather HardRainNight, -Traffic 80, -FakePi
.\sim\start.ps1 -Quality Low -Windowed     # lighter, for a hot laptop
.\sim\start.ps1 -Pi 100.113.107.122        # the real Pi (Tailscale; 172.20.10.2 on its hotspot)
.\sim\start.ps1 -Pi 100.113.107.122 -Phone # also show the driver's phone in the window
.\sim\start.ps1 -FakePi -PhoneDemo          # the Sahi app in the window, no phone needed
.\sim\start.ps1 -Stop                      # close everything
```

**Driver cam:** the camera's live view sits on the right of the driving window. It shows the
face / eyes / alert chips and an eyes-shut meter up to the 8 s pull-over, and has **Calibrate**
(K, pad Square) and **Reset** (R, pad Options) buttons. It works with the real Pi, the webcam and
the fake Pi; `--no-cam` hides it.

**Phone panel** (`-Phone`, or `--phone`): the driver's phone, live on the left of the window, so the
Sahi app is seen reacting next to the car. Plug the phone in over USB with USB debugging on; it needs
`adb`, `scrcpy` and `ffmpeg` on PATH. View only: touch the real phone. **P** hides it. It shows the
whole phone screen, notifications included. A hard crash in the sim starts the app's real crash SOS
when the phone is paired with the real Pi, so use your own number as the contact while testing.

**Without a phone** (`-PhoneDemo`, or `--phone demo`): the app's web build runs in a hidden Chrome and
follows the same alerts and speed as the car; click it with the mouse ("I'm OK"). It never sends an SOS:
it ends with "DEMO: nothing was sent", its contacts are made up and its browser cannot reach the
internet. `start.ps1` builds it from `..\RTDMS-headlights\app` (the redesign) if that folder exists,
else from `app/`; it needs `node`, Chrome or Edge, and `npm ci` done once in the app folder.

**Dash cam:** like a dual dash cam, the car carries a front camera (windscreen, 1280x720) and a
rear camera (rear window, 960x540), 15 fps each, stamped with the camera name, date and time,
speed and GPS. Their last 15 s are always kept in memory. A hard crash (or **V**) saves 15 s
before + 5 s after as two files, `D:\RTDMS-dashcam\crash_<date>-<time>_front.avi` and
`..._rear.avi` (MJPEG, plays in Windows Media Player / VLC). `--dashcam DIR` changes the folder, `--no-dashcam` turns it off. A hard
crash also reaches the Pi as `crash: true`, which raises the phone's crash SOS (contract 1.6).

By hand: start the CARLA server, then the sim. Use `python -m`: Windows App Control blocks venv `.exe`
launchers.

```powershell
Start-Process D:\CARLA\CARLA_0.9.16\CarlaUE4.exe -ArgumentList '-windowed','-ResX=800','-ResY=600','-prefernvidia','-quality-level=Low'
```

| Goal | Command (after `cd sim`) |
|---|---|
| Drive with the real Pi | `D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --pi <pi-ip>` |
| No hardware: you play the driver with F-keys | `D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --fake-pi` |
| Hands-free demo of the whole pull-over | `D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --fake-pi unresponsive --scripted-driver` |
| Just drive | `D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app` |

`--pi` reads the runtime `:8090/alert` and the camera `:8080/status` (the live-demo ports) and
posts driving reports to `:8090/vehicle`. Other options: `--traffic 40`, `--weather ClearNight`
(also `HardRainNight`, `WetCloudyNoon`, ...), `--log` (per-tick CSV in `sim/sessions/`),
`--record <abs path>` (CARLA replay file), `--map`, `--res 1920x1080`, `--fullscreen`, `--no-vehicle`,
`--break-after-s 60` (fake Pi break reminder after 60 s). The CARLA server window only
spectates; you drive in the `RTDMS driving sim` window.

### Controls

| PlayStation pad | Keyboard | Action |
|---|---|---|
| Left stick | A / D | steer |
| R2 | W | throttle |
| L2 | S | brake |
| L2 again, after a stop | S again, after a stop | reverse (see below) |
| Cross | Q | reverse / drive, only at a stop |
| R1 | E | lane assist on / off (also a button under the driver camera) |
| Triangle | C | next view: bonnet, chase, cockpit |
| Options | R | reset the car |
| Square | K | calibrate the driver camera |
| — | V | dash cam: save the last 15 s now |
| Share / Create | L | start / stop the session log |
| — | H | show / hide engineering details (fps, map, driving metrics) |
| — | P | show / hide the phone panel (with `--phone`) |
| — | Esc | quit |

**Lane assist** (off at the start): hands off the steering, the car holds its lane and slows for sharp
bends; you keep the gas and brake. Steering always wins, so to change lanes hold the key until you are in
the next one, then let go. While it steers, your driving is not measured, so leave it off to show weaving.
Eyes, phone and gaze alerts work as usual.

**Keyboard steering** builds up while you hold the key and gets gentler with speed: tap to correct, hold
to turn. The gamepad is unchanged.

**Reverse:** stop, let go of the brake, then press it again: the brake pedal now drives backwards
and the throttle pedal brakes, then puts the car back in D. Or press Cross / Q at a stop and use the
throttle. Holding the brake at a stop never reverses. The cockpit view becomes a mirrored rear
camera with distance lines (red 0.5-1 m, amber 1-2 m, green 2-4 m). Reverse also works while an
alert limits the speed; when the car takes over it goes back to D.

Fake-Pi driver keys (with `--fake-pi`): F1 eyes shut, F2 phone call, F3 texting, F4 drowsy,
F5 looking away, F6 face out of view, F7 watch "I'm OK", F8 watch worn, F9 eating / drinking.

The pad is read through SDL's game-controller layer (DualShock 4 and DualSense, USB or
Bluetooth, no mapping). If Steam or DS4Windows runs, it may add a second virtual pad: close it if
inputs double up.

### Laptop webcam instead of the Pi camera

The webcam runs the real face model (`models/face`) and its output goes through the real fusion
code on the Pi's ports, so the car reacts to your own eyes with no Pi. It needs its own venv
(mediapipe wants numpy 2, CARLA wants numpy 1), made once:

```powershell
py -3.11 -m venv D:\CARLA\face-venv
D:\CARLA\face-venv\Scripts\python.exe -m pip install -e models\face -e fusion
D:\CARLA\face-venv\Scripts\python.exe -m pip install --no-deps -e sim
```

Then, with the CARLA server running, two terminals:

```powershell
D:\CARLA\face-venv\Scripts\python.exe -m rtdms_sim.webcam_pi
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.app --pi 127.0.0.1 --driver-keys
```

The first run calibrates in the webcam window: look at the screen 10 s with your eyes open, then
close them for 3 s. The profile is saved as `models/face/profiles/webcam.json`; recalibrate with
`c` in the window or `--calibrate`. The window shows the face mesh and the Pi's current alert.
The phone is not detected from the webcam: F2 call, F3 texting, F9 eating / drinking, F7 / F8 watch
still come from the sim's keys; your real eyes override F1 / F4 / F5 / F6. `--camera-index 1` picks another camera.

## What the car does

| Pi alert | Car |
|---|---|
| none | nothing |
| short beep, looking away | buzzer + "You are looking away. Please look at the road." (again every 6 s), flashing amber frame and LOOK AT THE ROAD on screen; the car does not act |
| repeated (drowsy, eating / drinking, or weaving) | 80 km/h limit; hands off, the car signals and moves right one lane at a time (waits for a gap) to the rightmost lane and lane-keep assist holds it |
| continuous (phone call / texting, or drowsy + weaving) | the same at 60 km/h |
| max (eyes shut 8 s: not responding) | pulls over at once: signal, change lanes right (waits for gaps, yields to traffic), move to the lane edge, stop at 2 m/s², park brake, hazards |
| max + emergency (10 s more with the watch, 20 s without) | the SOS goes out; the car is already stopping or stopped |

Everything is explained on screen and out loud (laptop speakers): the banner says what was seen
and what the car does, **CAR ACTIONS** lists every system acting (speed limit, lane assist, keep
right with lanes to go, indicator, hazards, park brake, buzzer pattern, SOS), the voice says it
once when it starts, once when the car reaches the right lane, as a reminder while it lasts, and
"All clear" when the limit is lifted; a subtitle shows what the voice says. The buzzer copies the
Pi's patterns (one beep / fast beeps / continuous / two-tone). The voice is Windows' offline
speech, made once into `sim/voice_cache/` (gitignored); `--no-sound` turns sound off.

Take the car back: **steer firmly (stick past ~38 %) for 0.4 s with your eyes open**. Braking
alone does not. A DMS that goes offline never starts an action, and never hands the wheel back
by itself either.

## Headless scenarios and evidence

```powershell
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.runner --all --quiet --out results\runs
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.report results\runs > results\scenario_results.md
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.latency --trials 20
```

The runner drives a scripted driver through each scenario on simulation time (about 7× faster
than real time), with the fake Pi running the real fusion code. 12 scenarios: baseline driving,
looking away, drowsy, phone, recover (takeover), unresponsive (with / without the watch, at night
in rain, in traffic), slump, weaving, weaving + drowsy eyes.

## Measuring on the hardware

The sim's own share of the latency is measured by `rtdms_sim.latency` (fusion decision → sim:
median ~50 ms, p95 ~110 ms at 10 Hz polling). Pi and laptop clocks are not synchronised, so for
**eyes shut → alert → car reacts** on the real hardware, film the driver's face and the sim
screen in one video (phone at 60 fps) and count frames between the eyes closing, the buzzer, and
the hazard lights / banner. Repeat 5× per driver.

Volunteer protocol (10–20 drivers, ~15 min each):
1. Consent; calibrate the camera on the Pi; start the sim with `--pi <ip> --log`.
2. Drive 4 min normally (builds the driving baseline; HUD shows "learning your baseline").
3. Phone call 15 s (pick the phone up), texting 15 s.
4. Look away 5 s, three times.
5. Weave on purpose for 60 s (slow drifts, sharp corrections).
6. Eyes shut, hands off the stick, until the car stops (pull-over starts at 8 s → stopped).
7. Repeat 6, but open your eyes and steer during the pull-over (takeover).
8. Save the session CSV (`sim/sessions/`) and the video; note age / glasses / lighting.

## Code

| File | Role |
|---|---|
| `controller.py` | pad / keyboard → steer, throttle, brake (deadzone, expo, speed lock, smoothing) |
| `bridge.py` | reads the Pi (`/alert`, camera `/status`), sends driving reports (`/vehicle`) |
| `reactions.py` | pure: alert → car mode, takeover, latching |
| `pullover.py` | pure: pull-over planner, Stanley steering, speed control |
| `driving_metrics.py` | pure: SDLP, reversals, line crossings, TLC, baseline, quality |
| `autodrive.py` | CARLA: lane geometry (junction-safe), lane / gap checks, car following |
| `drive.py` | one tick: Pi → reaction → control → CARLA → metrics → log |
| `app.py`, `hud.py` | the window (banner, CAR ACTIONS, subtitle, LOOK AT THE ROAD) |
| `explain.py` | pure: what to show and say for the alert and the car's reaction, and when to say it |
| `sound.py` | the Pi's buzzer patterns and the spoken explanations on the laptop speakers |
| `fake_pi.py` | virtual driver through the real `dms_fusion` code, on the Pi's ports |
| `webcam_pi.py` | laptop webcam → real `dms_face` model → the fake Pi (face venv) |
| `camera_view.py` | the driver-cam panel (MJPEG reader, chips, Calibrate / Reset) |
| `dashcam.py` | 15 s ring per dash cam (front, rear) with the stamp; crash clips as MJPEG AVIs on `D:` |
| `runner.py`, `report.py`, `latency.py` | headless scenarios, results table, link latency |
| `world_extras.py` | traffic, weather, GPS, collisions, leftover cleanup |
| `log.py` | per-tick CSV session log |

## Test

```powershell
cd sim; D:\CARLA\venv\Scripts\python.exe -m pytest; D:\CARLA\venv\Scripts\python.exe -m ruff check src tests
```

Unit tests cover the pure modules and need no CARLA server; the runner is the CARLA check.

## Known limits

- Driving in a sim is not driving a car: use it for the reaction chain and relative changes, not
  absolute road accuracy. A pad steers differently from a wheel (hence the per-driver baseline).
- In a real car, steering angle needs the CAN bus (OBD usually does not give it) and lane
  position needs a road-facing camera.
- Vehicle thresholds in fusion are stubs derived from the scripted driver; calibrate them on the
  volunteer sessions.
- Looking down at the keyboard can read as eyes closed in webcam mode.
- Keep right (like the pull-over) takes the rightmost *driving* lane, which can be an exit lane;
  it then follows the exit.
- The 60-car `unresponsive_traffic` runner scenario crashes inside CARLA's `world.tick()` (stack
  overflow) on 16 Dec, with the committed code too: not caused by keep right.
- Not yet run with the real Pi, camera, watch or pad: everything above was checked against the
  fake Pi (real fusion code) and the real `rtdms_pi` runtime over local HTTP.
