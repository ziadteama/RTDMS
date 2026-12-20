---
title: Module - bridge
tags:
  - sim
  - carla
  - module
  - pi-link
status: current
committed: true
module: sim/src/rtdms_sim/bridge.py
tests:
  - sim/tests/test_bridge.py
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/bridge.py
  - sim/tests/test_bridge.py
  - pi/src/rtdms_pi/http_debug.py
---

# Module - bridge

Back to [[CARLA Simulator Docs]] · Pi side: [[Pi Runtime]]

## Job

Reads the Pi:
- the fusion decision from the runtime's `/alert`;
- the eye state from the camera `/status`.

It also sends driving reports to `POST /vehicle`. It is read-only and fail-safe: anything that does not
answer, or answers with something unexpected, is "offline" or "unknown", never a guessed value. A
decision older than `stale_s` makes the bridge report offline, so the car never acts on old data
(`sim/src/rtdms_sim/bridge.py:1-7`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `ALERT_RANK` | `bridge.py:18` | `none 0, short_beep 1, repeated 2, continuous 3, max 4` |
| `PiState` | `bridge.py:25-38` | `online`, `pattern`, `reasons`, `emergency`, `episode`, `face`, `eyes_open`, `closure_ms`, `alert_age_s`; `rank` property |
| `parse_alert(d)` | `bridge.py:45-56` | `(pattern, reasons, emergency, episode)` or `None`; `emergency` is true only for `"unresponsive"` |
| `parse_camera(d)` | `bridge.py:59-70` | `(face, eyes_open, closure_ms)`; eyes open = face and `closure_ms <= 0` |
| `http_fetch` / `http_post` | `bridge.py:73-81` | `urllib`, 0.4 s timeout |
| `PiBridge` | `bridge.py:84-194` | poll thread; `state()` is cheap and safe every frame |
| `PiBridge.send_vehicle(report)` | `bridge.py:115-122` | queue the newest report only; sent on the next poll |
| `PiBridge.report_crash(hold_s=5.0)` | `bridge.py:124-130` | send `crash: true` now, and on every report for 5 s |
| `PiBridge.poll_once()` | `bridge.py:132-157` | POST the outbox, then GET alert and camera |
| `PiBridge.state()` | `bridge.py:159-177` | build `PiState` from fresh readings only |
| `pi_urls(host, 8090, 8080)` | `bridge.py:196-198` | `http://host:8090/alert`, `http://host:8080/status` (IPv6 bracketed) |
| `vehicle_url_for(alert_url)` | `bridge.py:201-203` | `/vehicle` next to `/alert` |

## Inputs and outputs

- **In (GET):** `/alert` JSON `{"pattern", "reasons", "emergency"?, "episode"?}` and camera `/status`
  JSON `{"face", "drowsiness": {"closure_ms"}}`.
- **Out (POST):** the `VehicleReport` JSON ([[Sim Driving Metrics]]), plus `"crash": true` after a
  hard collision.
- **To the sim:** `PiState` for [[Module - reactions]], [[Module - explain]], [[Module - hud]] and
  [[Module - camera_view]]. `camera_info` holds the raw camera status, for display only.

## Constants

| Name | Value | Line |
|---|---|---|
| `period_s` | 0.1 s (10 Hz) | `bridge.py:92` |
| `stale_s` | 1.0 s | `bridge.py:93` |
| HTTP timeout | 0.4 s | `bridge.py:73`, `:78` |
| crash `hold_s` | 5.0 s | `bridge.py:124` |
| runtime / camera ports | 8090 / 8080 | `bridge.py:196` |

> [!note] Failure handling
> A failed or invalid poll keeps the last good value until it goes stale. A bad payload never
> overwrites a good one (`bridge.py:147-157`). Failed POSTs are counted in `vehicle_failed`.

## Tests

`sim/tests/test_bridge.py`, 11 tests:
- payload parsing (`:14`, `:26`, `:32`)
- freshness and staleness (`:50`, `:68`)
- an invalid payload (`:82`)
- the vehicle outbox (`:92`)
- the crash flag (`:116`)
- no vehicle URL (`:135`)
- URL helpers (`:143`, `:149`)

The runner gives the bridge lambdas instead of HTTP ([[Module - runner]]).
