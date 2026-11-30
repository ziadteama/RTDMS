## Scenario results (12/12 pass)

Headless runner, CARLA 0.9.16, Town04 highway, scripted driver at 100 km/h, fake Pi running the real `dms_fusion` code on simulation time. Times are seconds from the scenario start (the driver's eyes shut at 10 s in the emergency scenarios).

| Scenario | Expected | Alerts (s) | Car (s) | Emergency → stopped | Final lane | Right lane blocked | Collisions | Result |
|---|---|---|---|---|---|---|---|---|
| baseline | no alert, driver drives | - | - | - | 2 lane(s) to the right | - | none | PASS |
| distracted | short beep, driver drives | short_beep 10s | - | - | 2 lane(s) to the right | - | none | PASS |
| drowsy | repeated: 80 km/h cap + lane-keep assist | repeated 10s | speed limited 10s | - | 2 lane(s) to the right | - | none | PASS |
| phone | continuous: 60 km/h cap + lane-keep assist | continuous 10s | speed limited 10s | - | 2 lane(s) to the right | - | none | PASS |
| recover | WAITING, then the driver takes the car back | repeated 11.5s, max 18s | speed limited 11.5s, holding lane 18s | - | 3 lane(s) to the right | - | none | PASS |
| slump | stops in the rightmost lane | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, holding lane 18s, pulling over 38.03s, stopped 61.6s | 23.6 s | rightmost, +0.44 m | - | none | PASS |
| unresponsive | stops in the rightmost lane | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, holding lane 18s, pulling over 38.03s, stopped 61.6s | 23.6 s | rightmost, +0.44 m | - | none | PASS |
| unresponsive_night_rain | stops in the rightmost lane at night in heavy rain | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, holding lane 18s, pulling over 38.03s, stopped 61.6s | 23.6 s | rightmost, +0.44 m | - | none | PASS |
| unresponsive_traffic | stops in the rightmost lane, waiting for gaps in traffic | repeated 11.5s, max 18s, max+emergency 38.03s | speed limited 11.5s, holding lane 18s, pulling over 38.03s, stopped 68.17s | 30.1 s | rightmost, +0.41 m | 11.9 | none | PASS |
| unresponsive_watch | stops in the rightmost lane, sooner (watch) | repeated 11.5s, max 18s, max+emergency 28.03s | speed limited 11.5s, holding lane 18s, pulling over 28.03s, stopped 47.17s | 19.1 s | rightmost, +0.46 m | - | none | PASS |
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

### Link latency (fake Pi over real HTTP on this laptop)

```text
fusion decision -> sim sees it, 20 trials, poll every 100 ms:
  median 54 ms, p95 110 ms, max 110 ms, min 0 ms
```

The sim acts on the next 33 ms tick after it sees a decision. The camera and fusion on the Pi add their own latency, measured on the hardware (sim/README.md).
