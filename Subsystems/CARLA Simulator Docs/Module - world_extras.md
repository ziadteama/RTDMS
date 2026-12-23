---
title: Module - world_extras
tags:
  - sim
  - carla
  - module
status: current
committed: true
module: sim/src/rtdms_sim/world_extras.py
tests: []
updated: 2026-12-22
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/world_extras.py
---

# Module - world_extras

Back to [[CARLA Simulator Docs]]

## Job

Optional world dressing: traffic, weather and night, the GPS position, collisions, and cleaning up
leftovers (`sim/src/rtdms_sim/world_extras.py:1`).

## Key classes and functions

| Name | Line | What |
|---|---|---|
| `spawn_traffic(client, world, near, count, seed=7, radius_m=600, tm_port=8000)` | `world_extras.py:11-49` | `count` autopilot cars (4 wheels, `role_name` `traffic`) on spawn points 15–600 m from the start; Traffic Manager in sync mode, 2.5 m to the car ahead |
| `clear_leftovers(client, world)` | `world_extras.py:52-70` | destroys `hero` / `traffic` cars and their sensors left by a session that crashed |
| `spawn_alongside(client, world, hero_wp, offsets_m=(-28, 6, 40), speed_kmh=50, seed=11)` | `world_extras.py:73-122` | cars in every lane to the hero's right, behind / beside / ahead, holding a speed (runner's traffic test) |
| `release_traffic(client, tm_port=8000)` | `world_extras.py:125-126` | Traffic Manager out of sync mode |
| `set_weather(world, name)` | `world_extras.py:148-164` | our own light (`OUR_WEATHER`, `world_extras.py:131-145`: `ClearAfternoon`, a 28° sun with some cloud; uncommitted, 22 Dec) or a CARLA preset by name; returns true for a `Night` or `Sunset` preset (headlights on) |
| `geolocation(map, loc)` | `world_extras.py:167-171` | (latitude, longitude): the "GPS" the SOS would carry |
| `Collisions` | `world_extras.py:174-188` | collision sensor on the hero; events are (sim frame, other actor type, impulse) |

## Inputs and outputs

- **In:** the CARLA client, world and hero car.
- **Out:**
  - actors, which the caller adds to `Sim.extra_actors` so they are destroyed on close;
  - collision events for [[Module - app]];
  - GPS for the STOPPED banner and the dash cam stamp.

## Tests

No unit tests (needs CARLA). Traffic and weather are exercised by the `unresponsive_traffic` and
`unresponsive_night_rain` runner scenarios ([[Sim Testing]]).
