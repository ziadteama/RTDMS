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
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/hud.py
---

# Module - hud

Back to [[CARLA Simulator Docs]] · what it says: [[Module - explain]]

> [!warning] Uncommitted (22 Dec)
> Redrawn from scratch: one gauge instead of text panels, one typeface, the limit as a road sign.

## Job

Everything drawn over the road, laid out like a car (`sim/src/rtdms_sim/hud.py:1-6`):

| Where | What |
|---|---|
| Bottom middle | speedometer with the cap marked on it, P / R / D, pedals, the speed-limit sign (or the steering wheel when there is no limit), warning lights: lane assist, right indicator, hazards, park brake |
| Bottom left | "What the car is doing": one line per system acting now; hidden while you just drive |
| Top left | driver monitor link, dash cam; H adds fps, map and driving metrics |
| Top middle | the warning sign, with the voice subtitle under it |
| Top right | the driver camera ([[Module - camera_view]]) |
| Left | the phone, with `--phone` ([[Module - phone]]) |

All sizes scale with the window height (0.68-1.6 times the 1080p size). Text is Bahnschrift, the
road-sign face that ships with Windows, regular weight only: pygame fakes bold by smearing, and picks
the Light file for "segoeui".

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `smooth(size, paint)` | `hud.py:38-42` | draws at 3 times the size and scales down, for clean edges |
| `card(...)`, `dot(...)` | `hud.py:46-77` | cached rounded panel and status dot |
| `telltale(name, ...)` | `hud.py:95-121` | dashboard warning lights |
| `limit_sign(limit, size)` | `hud.py:125-136` | the round speed-limit road sign |
| `wheel(size)` | `hud.py:140-154` | steering wheel, turned with the driver's steering |
| `Banner` | `hud.py:173-176` | `title`, `detail`, `color` |
| `Hud.draw_driving(...)` | `hud.py:194-250` | the instrument cluster |
| `Hud._gauge_face(...)` | `hud.py:252-286` | speedometer; redrawn only when the number or the cap changes; red above the cap |
| `Hud.draw_actions(...)` | `hud.py:289-311` | what the car is doing: bottom left, or bottom right while the phone panel is shown |
| `Hud.draw_status(...)` | `hud.py:314-338` | link and dash cam lines, details |
| `Hud.phone_box()`, `draw_phone(...)` | `hud.py:341-358` | the phone panel: its place, the picture or what to do |
| `Hud.draw_banner(...)` | `hud.py:367-385` | warning sign: dark letters on amber, white on red |
| `Hud.draw_caption(...)` | `hud.py:387-418` | voice subtitle |
| `Hud.draw_gaze(...)` | `hud.py:420-433` | "Look at the road" sign and amber light from the edges, 1.5 flashes a second |
| `Hud.draw_reversing(...)` | `hud.py:454-461` | distance lines and which pedal goes back |

Drawing all of it takes 2-4 ms a frame at 1920x1080 (measured 22 Dec without CARLA).

## Inputs and outputs

- **In:** `StepOut` values, `PiState`, a `Banner`, `actions()` rows and the caption text, all from
  [[Module - app]].
- **Out:** drawing on the pygame screen.

## Tests

No unit tests (needs a display). Check it by running the app ([[Sim Testing]]).
