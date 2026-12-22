---
title: Sim Controls
tags:
  - sim
  - carla
  - howto
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/controller.py
---

# Sim Controls

Back to [[CARLA Simulator Docs]]. How the stick is shaped: [[Module - controller]].

The pad is read through SDL's game-controller layer, so a DualShock 4 and a DualSense read the same,
over USB or Bluetooth (`sim/src/rtdms_sim/app.py:205-232`, `sim/README.md:87-89`). The first
connected pad is used, and it can be plugged in later (`app.py:430-431`). With no pad, the keyboard
drives (`app.py:452`).

## Driving

| PlayStation pad | Keyboard | Action | Code |
|---|---|---|---|
| Left stick (X axis) | A / D, or ← / → | steer | `app.py:228`, `app.py:238` |
| R2 | W, or ↑ | throttle | `app.py:229`, `app.py:239` |
| L2 | S, or ↓ | brake | `app.py:230`, `app.py:240` |
| Cross (SDL button A) | Q | toggle reverse | `app.py:432-433` |
| Triangle (SDL Y) | C | cockpit / chase camera | `app.py:434-435` |
| Options (SDL Start) | R | reset the car (with the driver cam: its Reset button) | `app.py:436-440` |
| Square (SDL X) | K | calibrate the driver camera (only with the driver cam) | `app.py:441-442` |
| — | V | dash cam: save now (15 s before + 5 s after) | `app.py:445-446` |
| Share / Create (SDL Back) | L | start / stop the session log | `app.py:447-448` |
| — | Esc, or close the window | quit (renders crash road clips first) | `app.py:428-429` |
| Mouse left click | — | Calibrate / Reset buttons on the driver-cam panel | `app.py:443-444` |

> [!warning] Reverse only works when no alert is active
> The reverse toggle reaches the car only in NORMAL mode: `drive.step(raw, reverse and
> drive.machine.mode is Mode.NORMAL)` (`app.py:456`). During any alert (speed limit, waiting,
> pull-over, stopped) the car stays in drive. The HUD still shows `gear R` because it is given the
> toggle itself (`app.py:484`, `hud.py:70`). Lane assist also turns off while reversing
> (`drive.py:318`).

> [!info] Taking the car back
> Steer firmly with your eyes open: `|stick| >= 0.3` after the 8 % deadzone, held for 0.4 s
> (`reactions.py:61-62`, `reactions.py:121-136`). Braking alone does not count
> (test `test_brake_alone_is_not_a_takeover`, `sim/tests/test_reactions.py:84`).

> [!question] README says ~38 %, the code gives ~36 %
> After `deadzone()` (`controller.py:45-50`), 0.3 needs a raw stick of 0.08 + 0.3 × 0.92 = 0.356.
> `sim/README.md:135` says "past ~38 %". The scripted driver uses 0.45 (`runner.py:97`).

## Fake-Pi driver keys

These work with `--fake-pi` (in-process) or `--driver-keys` (sent to a separate fake Pi as
`POST /driver`). Each key toggles one field of the virtual driver (`app.py:44-54`, `app.py:244-267`).

| Key | Field | Effect in fusion |
|---|---|---|
| F1 | `eyes_closed` | closure grows; drowsy after 1.5 s (`fake_pi.py:33`); MAX after 8 s |
| F2 | `call` | phone call → `continuous` |
| F3 | `texting` | texting → `continuous` |
| F4 | `drowsy` | face drowsy → `repeated` |
| F5 | `distracted` | looking away → `short_beep` |
| F6 | `face` | face out of view |
| F7 | `ack` | watch "I'm OK", a momentary press, valid 2 s (`fake_pi.py:34`) |
| F8 | `worn` | watch worn: the response window is 10 s instead of 20 s |
| F9 | `eating` | eating / drinking → `repeated` |

> [!warning] Uncommitted
> F9 / `eating` is in the working tree only (20 Dec).

In webcam mode your real eyes override F1, F4, F5 and F6. F2, F3, F9, F7 and F8 still come from the
keys (`sim/README.md:113-114`).

## Steam and DS4Windows

If Steam or DS4Windows is running, it may add a second, virtual pad. Close it if the inputs double up
(`sim/README.md:88-89`).
