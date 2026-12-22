## Scenario results (12/12 pass)

Headless runner, CARLA 0.9.16, Town04 highway, scripted driver at 100 km/h, fake Pi running the real `dms_fusion` code on simulation time. Times are seconds from the scenario start (the driver's eyes shut at 10 s in the emergency scenarios).

| Scenario | Expected | Alerts (s) | Car (s) | Unresponsive → stopped | Final lane | Right lane blocked | Collisions | Result |
|---|---|---|---|---|---|---|---|---|
| baseline | no alert, driver drives | - | - | - | 2 lane(s) to the right | - | none | PASS |
| distracted | short beep, driver drives | short_beep 10s | - | - | 2 lane(s) to the right | - | none | PASS |
| drowsy | repeated: 80 km/h cap + lane-keep assist | repeated 10s | speed limited 10s | - | 2 lane(s) to the right | - | none | PASS |
| phone | continuous: 60 km/h cap + lane-keep assist | continuous 10s | speed limited 10s | - | 2 lane(s) to the right | - | none | PASS |
| recover | pull-over starts, then the driver takes the car back | repeated 11.5s, max 18s | speed limited 11.5s, pulling over 18s | - | 2 lane(s) to the right | - | none | PASS |
| slump | stops in the rightmost lane | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, pulling over 18s, stopped 39.27s | 21.3 s | rightmost, +0.65 m | - | none | PASS |
| unresponsive | stops in the rightmost lane | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, pulling over 18s, stopped 39.27s | 21.3 s | rightmost, +0.65 m | - | none | PASS |
| unresponsive_night_rain | stops in the rightmost lane at night in heavy rain | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, pulling over 18s, stopped 39.27s | 21.3 s | rightmost, +0.65 m | - | none | PASS |
| unresponsive_traffic | stops in the rightmost lane, waiting for gaps in traffic | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, pulling over 18s, stopped 40.57s | 22.6 s | rightmost, +0.66 m | 1.3 | none | PASS |
| unresponsive_watch | stops in the rightmost lane, sooner (watch) | repeated 11.5s, max 18s, max+emergency 28.03s | speed limited 11.5s, pulling over 18s, stopped 39.27s | 21.3 s | rightmost, +0.65 m | - | none | PASS |
| weaving | vehicle-only alert, lane-keep assist, no crash | repeated 209.13s | speed limited 209.13s | - | 2 lane(s) to the right | - | none | PASS |
| weaving_drowsy_eyes | escalates to continuous when eyes agree | repeated 209.13s, continuous 230s | speed limited 209.13s | - | 2 lane(s) to the right | - | none | PASS |

### Driving-behaviour metrics (good-quality reports only)

| Scenario | Part | Good reports | Max SDLP (m) | Max SDLP ratio | Max reversals/min | Max reversal ratio | Max line crossings/min |
|---|---|---|---|---|---|---|---|
| baseline | before weave | 120 | 0.255 | 1.551 | 7.004 | 1.051 | 0.0 |
| weaving | before weave | 20 | 0.138 | 0.84 | 7.004 | 1.051 | 0.0 |
| weaving | after weave | 100 | 0.265 | 1.613 | 24.013 | 3.602 | 2.001 |
| weaving_drowsy_eyes | before weave | 20 | 0.138 | 0.84 | 7.004 | 1.051 | 0.0 |
| weaving_drowsy_eyes | after weave | 100 | 0.265 | 1.613 | 24.013 | 3.602 | 2.001 |
