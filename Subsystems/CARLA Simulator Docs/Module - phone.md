---
title: Module - phone
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/phone.py
tests:
  - sim/tests/test_phone.py
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/phone.py
  - sim/src/rtdms_sim/phone_demo.mjs
  - sim/tests/test_phone.py
---

# Module - phone

Back to [[CARLA Simulator Docs]] · the app it shows: [[Mobile App]]

> [!warning] Uncommitted; the USB mode has not run with a real phone yet (22 Dec)
> The USB mode was tested with a stand-in `adb` that streams a screenshot of the Sahi app. The demo mode
> ran in the full simulator.

## Two modes

| Mode | Start | Shows | Clicks |
|---|---|---|---|
| USB | `start.ps1 -Phone`, `--phone` | your real phone | no |
| Demo | `start.ps1 -PhoneDemo`, `--phone demo` | the app's web build, no phone needed | yes |

## USB mode

Shows the driver's phone inside the sim window, over USB, so the Sahi app is seen reacting next to the
car. P hides and shows it.

1. `adb devices` finds the phone (the first one that is ready).
2. scrcpy's own server is copied to the phone's temporary folder and started. It sends the screen as raw
   H.264, at most 1024 px high (more if the panel is) and 30 fps. Nothing is installed.
3. ffmpeg decodes the stream into pictures of the panel's size.
4. The panel ([[Module - hud]]) draws the newest picture, or says what to do: plug in, allow debugging.

It reconnects by itself when the cable is pulled and plugged back.

## Demo mode

1. `start.ps1 -PhoneDemo` builds the app's web version into `sim/phone_app` (gitignored). It takes the
   Headlights redesign from `..\RTDMS-headlights\app` if that folder exists, else `app/`.
2. `phone_demo.mjs` serves it on a private local port and passes on the car's own `/alert` and `/status`,
   so it works with the fake Pi, the webcam and the real Pi.
3. It opens the page in a hidden Chrome or Edge and sends the pictures to the sim as PNG (no compression
   smudges), at most 60 a second. A picture is only sent when the screen changes.
4. The sim sends back mouse clicks and, ten times a second, the car's position and speed as the phone's
   GPS. A real phone gets it once a second; at that rate the speed on the panel jumped.

> [!important] It cannot send a real SOS
> - The app's web build always ends the SOS with "DEMO: nothing was sent" (`runEmergency` in
>   `app/src/services/emergency.ts`). `phone_demo.mjs --build` refuses an app without that line.
> - Its contacts are made up, no relay address is built in, and its browser can only reach 127.0.0.1.

Differences from a real phone: no vibration, sound, Bluetooth or phone-side crash detection. A crash comes
from the car through fusion, as with the real Pi. Say in a presentation that it is a simulated phone.

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `pick_device(adb_devices)` | `phone.py:29-37` | which phone, and the text for the user |
| `PhoneScreen(size)` | `phone.py:40-188` | background thread; `latest()` → (sequence number, RGB) or None; `status`; `close()` |
| `PhoneScreen._stream(...)` | `phone.py:109-139` | starts the server on the phone and reads until it ends |
| `PhoneScreen.decode(url)` | `phone.py:141-188` | the ffmpeg part |
| `DemoPhone(size, alert_url, camera_url)` | `phone.py:191-256` | the demo mode; `click()`, `gps()` |

## Things to know (USB mode)

- **Needs** `adb`, `scrcpy` and `ffmpeg` on PATH. The server only accepts its own version number, so it
  is read from `scrcpy --version`.
- **View only.** Clicks in the sim do not reach the phone.
- **The whole phone screen is shown**, notifications included. It is not recorded by the dash cam and not
  saved.
- **ffmpeg's `-fflags nobuffer` must not be used:** it drops the first key frame and the panel stays
  black. `test_phone.py` catches this.
- **A hard crash in the sim starts a real SOS** when the phone is paired with the real Pi
  ([[Sim Car Reactions and Escalation]]).

## Measured (22 Dec)

Demo mode, the panel at 390x866 (the app's own size at 1080p; it was 308x684):

| | Before | Now |
|---|---|---|
| Speed on the panel while accelerating | 1 update a second | 10 |
| Movement in the app (alarm pulse, countdown) | 30 pictures a second | 60, of which the sim shows its own frame rate |

First picture after 1-3 s. When the app opens its SOS screen, one picture is blank; the old panel had that too.

USB mode with the stand-in phone:

- First picture 2.4 s after start; about 0.03 s decoder delay; 29 pictures a second.
- The app at 1920x1080, Epic, 40 cars: 29.0 fps with the panel, 28.9 without.

## Tests

`sim/tests/test_phone.py`, 3 tests: choosing the phone and its messages; a real H.264 stream over TCP
whose last picture must appear while the screen stays still; the demo mode follows the alert, takes clicks
and speed, and cannot reach the internet (a small page stands in for the app).
