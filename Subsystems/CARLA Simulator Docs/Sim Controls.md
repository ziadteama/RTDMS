---
title: Sim Controls
tags:
  - sim
  - carla
  - howto
status: current
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/controller.py
---

# Sim Controls

Back to [[CARLA Simulator Docs]]. How the stick is shaped: [[Module - controller]].

The pad is read through SDL's game-controller layer, so a DualShock 4 and a DualSense read the same,
over USB or Bluetooth (`sim/src/rtdms_sim/app.py:224-251`, `sim/README.md:119-121`). The first
connected pad is used, and it can be plugged in later (`app.py:494-495`). With no pad, the keyboard
drives (`app.py:523`).

## Driving

| PlayStation pad | Keyboard | Action | Code |
|---|---|---|---|
| Left stick (X axis) | A / D, or ← / → | steer | `app.py:247`, `app.py:257` |
| R2 | W, or ↑ | throttle | `app.py:248`, `app.py:258` |
| L2 | S, or ↓ | brake | `app.py:249`, `app.py:259` |
| R1 (SDL right shoulder) | E | lane assist on / off ([[#Lane assist]]) | `app.py:499-500` |
| Cross (SDL button A) | Q | reverse / drive, only at a stop ([[#Reverse]]) | `app.py:496-498` |
| Triangle (SDL Y) | C | next view: bonnet (default), chase, cockpit | `app.py:501-502` |
| Options (SDL Start) | R | reset the car (with the driver cam: its Reset button) | `app.py:503-507` |
| Square (SDL X) | K | calibrate the driver camera (only with the driver cam) | `app.py:508-509` |
| — | V | dash cam: save now (15 s before + 5 s after) | `app.py:516-517` |
| Share / Create (SDL Back) | L | start / stop the session log | `app.py:518-519` |
| — | H | show / hide engineering details: fps, map, driving metrics | `app.py:512-513` |
| — | P | show / hide the phone panel (with `--phone`) | `app.py:514-515` |
| — | Esc, or close the window | quit (renders crash road clips first) | `app.py:492-493` |
| Mouse left click | — | Calibrate / Reset / Lane assist buttons on the driver-cam panel | `app.py:510-511` |

## Keyboard steering

A key is all or nothing, so it has its own shaping (`controller.py:75-77`): the steering builds up over
0.15 s while the key is held, returns in 0.2 s, and its maximum falls with speed squared. Tap to correct,
hold to turn. The gamepad keeps its own shaping ([[Module - controller]]).

## Lane assist

Off at the start. When on, with your hands off the steering, the car holds the lane it is in and slows for
sharp bends (`drive.py:304-411`). You keep the gas and brake.

- Steering always wins. To change lanes, hold the key until you are in the next lane, then let go.
- The dashboard's lane icon is green while it steers; "What the car is doing" shows it too.
- During an alert the car switches its own lane assist on, whatever this button says.
- While it steers, your driving is not measured ([[Sim Driving Metrics]]): leave it off to show weaving.

## Reverse

There are two ways in, both only when the car is slower than 4 km/h (`Gearbox`, `controller.py:131-171`):

| How | Then |
|---|---|
| Stop, let go of the brake, press it again (L2 / S) | the brake pedal drives backwards; the throttle pedal brakes, then goes back to D |
| Cross / Q at a stop | the throttle pedal drives backwards; press again at a stop for D |

- Holding the brake at a stop never reverses: it has to be let go first.
- While moving, Cross / Q is refused and the screen says to stop first (`app.py:496-498`).
- Reverse works in NORMAL and CAPPED, so also while an alert limits the speed. When the car takes over
  it goes back to D, so control never comes back in reverse (`app.py:527-531`).
- The bonnet or cockpit view turns into a mirrored rear camera with distance lines on the ground: red
  0.5-1 m, amber 1-2 m, green 2-4 m (`drive.py:173-178`, `app.py:339-350`). The chase view stays.
- Lane assist is off while reversing (`drive.py:365`).

> [!warning] Uncommitted (22 Dec)
> Before this, Cross / Q was ignored during any alert while the screen still showed `gear R`.

> [!info] Taking the car back
> Steer firmly with your eyes open: `|stick| >= 0.3` after the 8 % deadzone, held for 0.4 s
> (`reactions.py:61-62`, `reactions.py:121-136`). Braking alone does not count
> (test `test_brake_alone_is_not_a_takeover`, `sim/tests/test_reactions.py:84`).

> [!question] README says ~38 %, the code gives ~36 %
> After `deadzone()` (`controller.py:54-59`), 0.3 needs a raw stick of 0.08 + 0.3 × 0.92 = 0.356.
> `sim/README.md:167` says "past ~38 %". The scripted driver uses 0.45 (`runner.py:97`).

## Fake-Pi driver keys

These work with `--fake-pi` (in-process) or `--driver-keys` (sent to a separate fake Pi as
`POST /driver`). Each key toggles one field of the virtual driver (`app.py:50-60`, `app.py:264-287`).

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
keys (`sim/README.md:145-146`).

## Steam and DS4Windows

If Steam or DS4Windows is running, it may add a second, virtual pad. Close it if the inputs double up
(`sim/README.md:120-121`).
