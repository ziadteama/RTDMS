---
title: Module - hud
tags:
  - sim
  - carla
  - module
status: current
committed: false
module: sim/src/rtdms_sim/hud.py
tests: []
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/hud.py
---

# Module - hud

Back to [[CARLA Simulator Docs]] · what it says: [[Module - explain]]

> [!warning] Uncommitted
> The working tree removed `PATTERN_COLOR`, `PATTERN_TEXT` and `alert_banner`. It added
> `draw_actions`, `free_span`, `draw_caption`, `draw_gaze` and `right_panel_w` (16 Dec).

## Job

The heads-up display:
- speed and inputs;
- DMS link status;
- the banner;
- the CAR ACTIONS list;
- the voice subtitle;
- the eyes-on-the-road warning (`sim/src/rtdms_sim/hud.py:1-2`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `Banner` | `hud.py:17-20` | `title`, `detail`, `color` |
| `Hud.__init__` | `hud.py:24-32` | fonts (Consolas, Segoe UI); `right_panel_w` set by the app each frame |
| `Hud.panel(...)` | `hud.py:44-53` | translucent rounded box |
| `Hud.draw_driving(...)` | `hud.py:55-78` | speed, cap, steer / throttle / brake bars, `gear R/D`, input source, mode (+ "(assist)") |
| `Hud.draw_status(...)` | `hud.py:80-99` | DMS online / offline, pattern, reasons, fps, map, extra lines |
| `Hud.draw_banner(...)` | `hud.py:101-111` | the top banner |
| `Hud.draw_actions(...)` | `hud.py:126-142` | CAR ACTIONS above the driving panel |
| `Hud.free_span(surf)` | `hud.py:144-147` | road view between the left panels (x 392) and the driver-cam panel |
| `Hud.draw_caption(...)` | `hud.py:149-174` | subtitle with a speaker icon, wrapped inside the free span |
| `Hud.draw_gaze(surf, now)` | `hud.py:176-195` | flashing amber 24 px frame (3 Hz) and LOOK AT THE ROAD, shrunk to fit the free span |

## Inputs and outputs

- **In:** `StepOut` values, `PiState`, a `Banner`, `actions()` rows and the caption text, all from
  [[Module - app]].
- **Out:** drawing on the pygame screen.

> [!note] `gear R` is the toggle, not the car
> `draw_driving` prints the reverse toggle (`hud.py:70`). The car only reverses in NORMAL mode
> ([[Sim Controls]]).

## Tests

No unit tests (needs a display). Check it by running the app ([[Sim Testing]]).
