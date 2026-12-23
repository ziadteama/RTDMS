---
title: "CARLA Simulator — build record, start to finish (30 Nov – 2 Dec 2026)"
tags:
  - subsystem
  - simulation
  - fusion
  - testing
  - record
aliases:
  - CARLA build record
  - sim build log
status: implemented (driven with the real Pi camera and a PS4 pad, 2 Dec; watch and buzzer pending)
updated: 2026-12-02
code_path: sim
---

# CARLA Simulator — build record

↑ [[Home]] | [[CARLA Driving Simulation Plan]] | [[Open Items and Next Steps]] | [[Pi Runtime]]

Related: [[Face Subsystem]] (the face model the webcam runs) · [[Physiology New Approach]] (the
watch's "I'm OK" and the 10 s / 20 s emergency wait) · [[WhatsApp SOS Relay]] and [[Mobile App]]
(the SOS that `emergency` triggers) · decisions D36-D46 in [[Project Log 2026-11]].

This note records how the driving simulator was built, from the first idea to the version
running today, in the order it happened. It gives every request, decision, problem, fix and
number, and the commit each piece landed in.

- **The plan** (options A–E, phases, decisions, risks): [[CARLA Driving Simulation Plan]].
- **How to run it:** `sim/README.md`.
- **Latest results table:** `sim/results/scenario_results.md`.

All times are local (Cairo, UTC+2). Everything is committed on local branches only: nothing is
pushed and no pull request is open.

---

## 1. Summary

A driver sits at the laptop and drives a car in **CARLA 0.9.16** on the **Town04 highway**.
The RTDMS driver monitor watches them:
- **Today:** the laptop webcam runs the real face model.
- **Later:** the Pi camera, the Garmin watch and the buzzer.

The monitor's fusion decision goes to the simulator, and the car reacts:

| Driver state | Fusion alert | The car |
|---|---|---|
| alert | `none` | nothing |
| glance away, break reminder | `short_beep` | banner only |
| drowsy, or weaving | `repeated` | 80 km/h cap; lane-keep assist when the hands are off |
| phone call / texting, or drowsy + weaving | `continuous` | 60 km/h cap; lane-keep assist |
| eyes shut 8 s (not responding) | `max` | **pulls over at once:** signal, change lanes right (waits for gaps), move to the lane's right edge, stop at 2 m/s², park brake, hazards |
| 10 s more with the watch, 20 s without | `max` + `emergency` | the SOS goes out; the car is already stopping or stopped |

- **Takeover:** steering firmly with the eyes open hands the car back. Braking alone does not.
- **Driving as an input:** the sim measures the driver's own driving (lane wobble, steering
  reversals, line crossings) and sends it back to fusion. That is a third input next to the
  camera and the watch, and it can raise an alert by itself.

**State on 2 Dec 2026:**
- 12 of 12 headless CARLA scenarios pass, with no collisions.
- 71 unit tests pass, and ruff is clean.
- The driver has driven it with the real face model on the webcam (keyboard, no pad).
- **Later on 2 Dec (§16):** driven with a **PS4 pad** against the **real Pi**: its IR camera shows
  live in a driver-cam panel in the CARLA window, a guardrail crash raised `max` on the Pi, and
  the new **dash cam** saved the 20 s around the crash to `D:\RTDMS-dashcam`. 78 unit tests.
- Not yet run with the watch or the buzzer; the crash SOS on the phone is built and unit-tested
  but not yet seen end to end (§16.7).

---

## 2. Timeline

| When | What happened | Commit |
|---|---|---|
| 30 Nov 16:45 | The user asks for a simulation in which the car responds to their state and parks itself when they're in a severe condition. Claude suggests a driver-in-the-loop sim with a reaction ladder and driving behaviour as an extra signal. | — |
| 30 Nov 18:13–18:34 | "Just install CARLA and help me with the setup": CARLA 0.9.16 downloaded, installed and smoke-tested | — |
| 30 Nov 18:39 | "List all the options … and a clear plan": the plan note is written | — |
| 30 Nov 18:41 | The user's four decisions (see §4) | — |
| 30 Nov 18:48 | Phase 0 built (drive with the pad). The user: "build every phase on your own … I'm going to sleep"; the overnight build starts | — |
| 30 Nov 18:49 | Phase 0 committed | `ca5c6f2` |
| 30 Nov 19:14 | Phases 1–2: the bridge to the Pi, the car reacts, pull-over, takeover | `d466d97` |
| 30 Nov 19:21 | Phase 3: driving-behaviour metrics and the session log | `1ec725a` |
| 30 Nov 19:26 | Phase 4, fusion and Pi side (branch `fusion/vehicle-signal`) | `924e474` |
| 30 Nov 19:26 | That branch merged into `sim/carla-sim` | `fce038f` |
| 30 Nov 19:37 | Phase 4, sim side: driving reports go to the Pi | `8b632a8` |
| 30 Nov 20:08 | Phases 5–6: scenarios, latency, results; traffic, night, GPS, crash | `491e4ae` |
| 30 Nov 20:11 | `--scripted-driver` demo, HUD shows the applied controls, ruff clean | `8af3964` |
| 30 Nov 20:13 | Docs: status, decisions, results, open items | `e434828` |
| 1 Dec 01:15 | The user wakes up and gets the summary. CARLA is closed because the laptop is running hot. | — |
| 1 Dec 03:17 | "Can we test it on the laptop's webcam": webcam mode | `49a8ce0` |
| 1 Dec 03:22 | First live drive: webcam and keyboard | — |
| 1 Dec 03:24 | "I slept and it gave me a drowsiness alert but didn't park": nod fix | `c1829bb` |
| 1 Dec 03:28 | Screenshot: the car "holding the lane" with the eyes open. Explained (§8.3). | — |
| 1 Dec 03:30 | "Shouldn't the car park right after I'm not responsive?": the pull-over moves to `max` | in `4242c85` |
| 1 Dec 03:35 | The user asks to see all the scenarios; listed (§9) | — |
| 2 Dec 14:54 | Run the app again for testing | — |
| 2 Dec 14:57 | "Make it more realistic": Epic quality, full screen, `start.ps1` | `4242c85` |
| 2 Dec 15:12 | Docs caught up; the cut-off results table repaired | `ccd81cd` |
| 2 Dec 15:17 | This record | `2941b53` |
| 2 Dec | "Raspberry Pi is here, I want to test on it and on the mobile app … the messages after collision": Tailscale fixed, Node installed, the crash → Pi → phone SOS path built (§16.1–16.3) | `325cfeb` |
| 2 Dec 15:43 | `start.ps1 -Pi <address>` drives against the real Pi | `0bca76c` |
| 2 Dec 15:52 | "Put the stream on CARLA … creative … a reset button and a calibration button": driver-cam panel (§16.4) | `f0db7aa` |
| 2 Dec ~18:20 | "Connect to the Pi and test the cam … make it like a dash cam … save it on D drive": the Pi's crashed vision thread found and fixed, dash cam built (§16.5–16.6) | (this commit) |
| 2 Dec ~18:29 | First drive against the real Pi with a PS4 pad; guardrail crash; clip saved (§16.7) | — |

---

## 3. Choosing and installing the simulator (30 Nov)

### 3.1 The options offered

| Option | For | Against |
|---|---|---|
| A light highway sim built in Python/pygame or the browser (**Claude's first pick**) | done in days, runs anywhere, full control of the pull-over | looks like a toy |
| **CARLA** (chosen by the user) | realistic, Python API, Traffic Manager, weather, sensors | needs a strong GPU, long setup |
| BeamNG.tech | best physics, free academic licence | heavy |

The user chose CARLA ("Just install CARLA").

### 3.2 Installation

| Item | Value |
|---|---|
| Version | **CARLA 0.9.16** (Unreal Engine 4), Windows package, 7.3 GB zip |
| Location | `D:\CARLA\CARLA_0.9.16` (the zip is still in `D:\CARLA\download` and can be deleted) |
| Why not 1.0 | CARLA 1.0 (UE5) is a 13 GB download built for 16 GB+ graphics cards. The laptop's RTX 4060 has 8 GB. |
| Client venv | `D:\CARLA\venv`: Python 3.11, `carla==0.9.16`, `numpy<2`, `pygame`, later `ruff`, with `fusion` and `sim` installed editable |
| Not installed | `open3d` and `invertedai` (needed only for the examples' lidar viewer and AI traffic) |
| Smoke test | `D:\CARLA\smoke_test.py`: connected and spawned a Tesla on autopilot in Town10. It drove at ~29 km/h, then stopped at a red light. The server starts in ~9 s. |

**Windows App Control blocks the venv's `.exe` launchers** (`pytest.exe`, `ruff.exe`, entry-point
scripts), so everything runs as `python.exe -m <module>`. This holds for every command in this
note.

---

## 4. The plan and the user's decisions (30 Nov)

The plan note lists every option in five groups:
- **A:** the Pi drives the car.
- **B:** the in-car display.
- **C:** driving behaviour as a signal.
- **D:** scenarios and evidence.
- **E:** emergency extras.

It also lays out seven phases:

| Phase | Goal |
|---|---|
| 0 | Drive with the controller on Town04 |
| 1 | Read-only link to the Pi, plus the display |
| 2 | Car reactions and the pull-over (the core demo) |
| 3 | Measure driving behaviour |
| 4 | Driving behaviour into fusion (the only Pi change) |
| 5 | Scenarios and numbers for the report |
| 6 | Extras |

The user's answers to the four open questions:

| Question | Claude's suggestion | **User's decision** |
|---|---|---|
| Can driving behaviour alert on its own? | only a short beep on a lane departure | **"Can alert on its own"** |
| Where does the car stop if there is no shoulder? | rightmost lane with hazards | **"Stop at rightmost lane"** (it never looks for a shoulder) |
| What cancels the pull-over? | a firm brake | **"Controlling steer with eyes open again"**; a brake alone does not cancel |
| Which controller? | — | **PlayStation** (DualShock 4 / DualSense) |

Then: *"keep working on the phases, I'm going to sleep … build every phase on your own … make
your own decisions."* Claude worked under two rules: commit locally only, never push; and
record every decision made alone in the plan note, for review.

---

## 5. The overnight build, phase by phase (30 Nov, 18:49 – 20:13)

### Phase 0 — drive with the pad (`ca5c6f2`)

- **`app.py`:**
  - Spawns a Tesla on the Town04 highway in an inner lane, with a cockpit camera and a chase
    camera.
  - HUD: speed, gear, throttle, brake, steering.
  - CARLA runs **synchronous at 30 Hz**, paced to real time.
- **`controller.py`:** the PlayStation pad through SDL's game-controller layer
  (`pygame._sdl2.controller`). That gives the same button names on a DualShock 4 and a
  DualSense, over USB or Bluetooth, and the pad can be plugged in while the sim runs. The
  keyboard is the fallback.
- **Input shaping (`InputConfig`):**

  | Setting | Value | Why |
  |---|---|---|
  | stick deadzone | 0.08 | ignore stick drift |
  | trigger deadzone | 0.04 | |
  | expo | 0.6 (0 = linear, 1 = cubic) | gentler near the centre |
  | full lock up to | 20 km/h | |
  | lock left at 110 km/h | 35 % | a stick is twitchy at speed |
  | steering time constant | 0.08 s | smoothing |

- **Controls:**

  | Action | Pad | Keyboard |
  |---|---|---|
  | steer | left stick | A / D |
  | throttle | R2 | W |
  | brake | L2 | S |
  | reverse | Cross | Q |
  | cockpit / chase camera | Triangle | C |
  | reset the car | Options | R |
  | start / stop the log | Share | L |
  | quit | — | Esc |

- **Checked:**
  - 29.7 fps at 1280×720.
  - 8 input-shaping tests pass.
  - A scripted lane-follow through the same input shaping stayed within 0.44 m of the lane
    centre for 20 s at up to 67 km/h, with no collisions.
  - Exiting puts the server back in async mode and removes the car.
- **Found:** the Town04 highway is 4 lanes each way, with real `Shoulder` lanes on the right.
  Decision 2 (stop in the rightmost driving lane) stands anyway.
- **Not checked:** a real pad. None was connected, so the shaping values are defaults.

### Phases 1–2 — the car reacts to the Pi (`d466d97`)

**Phase 1, the bridge (`bridge.py`):**
- Polls the Pi runtime's `GET /alert` (port 8090 in the live-demo setup) and the camera's
  `GET /status` (port 8080) 10× a second, from a background thread.
- Request timeout 0.4 s. A reply older than **1 s** counts as stale, and the HUD shows "DMS
  offline".
- **Fail-safe:** an offline DMS never starts a car action, and the bridge never guesses.
- `PiState` holds:
  - from `/alert`: `online`, `pattern`, `reasons`, `emergency`, `episode`, `alert_age_s`;
  - from the camera: `face`, `eyes_open`, `closure_ms`. Each is `None` when unknown.

**The fake Pi (`fake_pi.py`):**
- A virtual driver runs through the **real `dms_fusion` code**: the emergency monitor,
  `decide()` and the alert policy. It serves the same ports as the Pi.
- `--fake-pi` runs it inside the app. F-keys play the driver:

  | Key | Driver state |
  |---|---|
  | F1 | eyes shut |
  | F2 | phone call |
  | F3 | texting |
  | F4 | drowsy |
  | F5 | looking away |
  | F6 | face out of view |
  | F7 | watch "I'm OK" |
  | F8 | watch worn |

**Phase 2, the reactions (`reactions.py`):**
- A pure state machine; time is an input, so it is tested without CARLA.
- Modes: `NORMAL`, `CAPPED` ("speed limited"), `WAITING` ("holding lane"), `PULLOVER`
  ("pulling over"), `STOPPED`.
- `ReactionConfig`:
  - speed caps: 80 km/h at `repeated`, 60 km/h at `continuous`;
  - `waiting_speed_kmh` = 50;
  - takeover: |stick| ≥ **0.3 after the deadzone** (about 38 % of the stick), held **0.4 s**,
    with the eyes open.
- Each `Reaction` carries: speed cap, hazards, car steers, hand brake, lane assist, took over.

**Phase 2, the pull-over (`pullover.py`):**
- A pure planner plus Stanley lane tracking with curvature feed-forward.
- `PulloverConfig`:

  | Step | Value |
  |---|---|
  | signal before the first move | 2 s |
  | lane changes at | 60 km/h |
  | settle in a lane before the next change | 2 s |
  | "no lane to the right" must hold | 1 s |
  | move to the edge at | 40 km/h, keeping 0.3 m from the right line |
  | ease down | 1.5 m/s² |
  | final stop | 2 m/s² |
  | at the end | park brake, hazards |
  | already slower than 2 m/s when it starts | stop in place |
  | right lane blocked 3 s | slow to 25 km/h so traffic passes |
  | still blocked after 25 s | stop in the current lane with hazards |

**Car driving (`autodrive.py`):**
- Lane geometry that stays correct through junctions. CARLA snaps to ramp connectors at
  Town04's on/off-ramps, and the lane tracker handles that.
- Curve speed.
- Compensation for the CARLA Tesla's steering curve: it steers only 70–80 % of the commanded
  angle at highway speed.

**Headless runner (`runner.py`):** a scripted driver on simulation time (~7× faster than real
time). All 7 scenarios at the time passed: every emergency stopped in the rightmost lane, with no
collisions.

### Phase 3 — measure the driving (`1ec725a`)

**`driving_metrics.py`** (pure):
- Measures over a **60 s window**, reported every 1 s:
  - SDLP (standard deviation of lane position);
  - steering reversal rate;
  - line crossings per minute;
  - minimum time-to-line-crossing;
  - speed SD.
- Each measure is compared against the driver's own **3-minute baseline**.
- Only driver-steered samples at ≥ 40 km/h count. Lane changes (a jump in offset) are excluded
  for 3 s.
- A quality flag: `calibrating`, `good`, `insufficient`, or `assisted`. A window must be at
  least 60 % full of the driver's own driving.

**`MetricsConfig` details:**
- A reversal counts at a gap of 0.01 normalised steer (≈ 0.7° road wheel, ~10° at the wheel).
- After a line crossing, the car must come back 0.35 m inside before the next crossing counts.
- Ratios never divide by less than 0.05 m.

**`VehicleReport` fields:** `t`, `quality`, `sdlp_m`, `sdlp_ratio`, `reversals_per_min`,
`reversal_ratio`, `line_crossings_per_min`, `min_tlc_s`, `speed_sd_kmh`, `valid_fraction`,
`baseline_done`.

**`log.py`:** one CSV row per tick, with a JSON header of the run settings, input shaping
included. Toggle it with L / Share, or start the app with `--log`. Files go to `sim/sessions/`,
which is gitignored.

**Checked in CARLA:** baseline and weaving runs separate clearly.

| Measure | Baseline (× own baseline) | Weaving (× own baseline) |
|---|---|---|
| SDLP | 1.55 | 4.28 |
| steering reversals | 1.05 | 5.85 |
| line crossings | 0 / min | 4 / min |

### Phase 4 — driving behaviour into fusion (`924e474`, `fce038f`, `8b632a8`)

The only change outside `sim/`. It sits on its own branch, **`fusion/vehicle-signal`**, cut from
`main`, and is then merged into `sim/carla-sim`. It touches 7 files (+274 / −12):
- **Fusion (`fusion/src/dms_fusion/__init__.py`):** `decide(vehicle=...)` accepts a driving
  report, and only one with quality `good`. The thresholds are stubs taken from the scripted
  driver:
  - **Weaving:**
    - Condition: (SDLP ≥ **2.5×** baseline **and** ≥ **0.35 m**) **or** (reversals ≥ **3×**
      baseline **and** ≥ **20/min**).
    - Effect: **REPEATED** alone, **CONTINUOUS** with drowsy eyes.
  - **Lane departures ≥ 2/min:** **SHORT_BEEP** alone, **REPEATED** when looking away.
  - `max` stays the emergency path only.
  - The absolute floors stop a very steady baseline from tripping a ratio.
- **Pi:**
  - `POST /vehicle` on the HTTP debug server: validated, with a 1 KB cap.
  - The report is kept in `RuntimeState` and ignored after **3 s**, the same stale rule as the
    camera.
  - The runtime passes it to `decide()`.
- **Tests:**
  - Fusion: 47 pass. Pi: the 26 tests in the files touched pass.
  - The full Pi suite has 21 Windows-only failures, and the same 21 fail on `main`.
  - Docker isn't installed, so the canonical Pi suite has not been run.
- **Sim side (`8b632a8`):**
  - The bridge posts each new report to `/vehicle` from its poll thread. Only the newest is
    sent, and it never blocks the drive loop. `--no-vehicle` turns this off.
  - The runner and `--fake-pi` feed the real fusion code the same way.
- **Bug found and fixed in CARLA (decision 6 below):**
  - A weaving alert switched on lane-keep assist. The assisted seconds pushed the weaving
    evidence out of the 60 s window, so the alert dropped. The driver drifted again and crashed.
  - Now the window holds **the driver's own driving only**: while the car steers, it pauses and
    the verdict holds.
- **Checked:**
  - Over 10 CARLA scenarios:
    - baseline driving raises nothing;
    - weaving alone raises REPEATED 9 s in, and lane-keep assist prevents the crash;
    - drowsy eyes + weaving escalate to CONTINUOUS;
    - every emergency stops in the rightmost lane.
  - Over local HTTP, the **real `rtdms_pi` runtime** plus the sim bridge: a weaving report gives
    REPEATED ("vehicle weaving"), which clears 3 s after the reports stop.

### Phases 5–6 — evidence and extras (`491e4ae`)

**Phase 5:**
- **`latency.py`:** the fake Pi over real HTTP. From the fusion decision to the sim seeing it:
  **median ~50 ms, p95 ~110 ms**, at 10 Hz polling.
- **`report.py`:** turns the runner's JSON (`sim/results/runs/*.json`) into the Markdown table
  `sim/results/scenario_results.md`.
- 12/12 scenarios passed, with no collisions.

**Phase 6** (`world_extras.py` and others):

| Extra | Flag / behaviour | State |
|---|---|---|
| Traffic | `--traffic N`, Traffic Manager in sync mode | built |
| Weather and night | `--weather` (`ClearNoon`, `ClearSunset`, `ClearNight`, `WetCloudyNoon`, `HardRainNight`, …); headlights on at night | built |
| CARLA recorder | `--record <abs path>` | built |
| GPS of the stop | `transform_to_geolocation`, shown in the "stopped" banner and in the results as "location sent with the SOS" | built |
| Crash | collision sensor → banner | banner only; no SOS from a crash |
| Break reminder | banner (`--break-after-s` for the fake Pi) | banner only; no routing to a rest area |

**Traffic driving:**
- The car follows a lead vehicle with a gap of 5 m + 2 s.
- Lane membership is measured against the lane itself, so bends no longer fool a straight-line
  check.

**CARLA quirk:** cars **batch-spawned mid-session never move**; the Traffic Manager ignores
them. Cars alongside are now spawned one by one.

**Clean-up:**
- The sim clears the hero car and traffic left over from a crashed session, and restores the
  weather.
- It never leaves the server in sync mode after a setup failure.

**First traffic result:** the right lane was blocked for 11.9 s. The car yielded, found gaps
and stopped in the rightmost lane 30 s after the emergency.

### Finishing touches (`8af3964`, `e434828`)

- **`--scripted-driver`** (with `--fake-pi`): the runner's scripted driver drives in the window.
  The whole sequence (drive, eyes shut, car takes over, pulls over, stops) can then be shown
  without a pad:
  `python -m rtdms_sim.app --fake-pi unresponsive --scripted-driver`.
- The HUD bars show what the car **applies** (for example, the brake held while stopped), not
  the driver's raw input.
- **ruff** (rules E, F, W, I, B, UP; line length 100) is clean. A test that read a variable
  before assigning it was fixed.
- **Docs:**
  - `sim/README.md`: run, controls, reactions, scenarios, measuring on hardware, a volunteer
    protocol, the code map, known limits.
  - The plan note: per-phase status, results, decisions and findings.
  - [[Open Items and Next Steps]], `CLAUDE.md` and `README.md` were updated.

---

## 6. Decisions Claude made alone overnight (for the team to review)

1. **Lane-keep assist at REPEATED and CONTINUOUS.** It was optional in the plan (A6). Without
   it, a driver whose eyes shut drifts unsteered for the 8 s before `max`. At 100 km/h on a bend,
   that left the lane in the runs. Hands on the stick always win.
2. **The car keeps control once it has it.** An offline DMS never *starts* an action. But in
   WAITING, pull-over or stopped, only a takeover hands the wheel back; a dropped link does not.
   With the DMS offline, a deliberate steer alone counts as takeover, because the eyes cannot be
   checked.
3. **After a takeover**, the same alert episode cannot take control again. A new one (the
   escalation to emergency) can.
4. **Pull-over in traffic:**
   - It waits for a clear right lane: 20 m behind, 25 m ahead.
   - Blocked 3 s: slow to 25 km/h. Blocked 25 s: stop in the current lane with hazards.
   - Already below 2 m/s when it starts (a jam): stop in place.
5. **Vehicle thresholds:** the stubs in Phase 4 above.
6. **The driving window counts the driver's own driving only** (the Phase 4 bug above).
7. **Vehicle reports go stale after 3 s** on the Pi.
8. **CARLA synchronous at 30 Hz** (not 20), paced to real time.

---

## 7. Morning after (1 Dec, 01:15)

- The user got the summary.
- CARLA was closed on request, because the laptop was working hard (it was using ~2.7 GB of
  memory).
- The user then asked for the list of phases (§5).

The question of pushing both branches and opening PRs was asked here and **is still
unanswered**.

---

## 8. Webcam mode and the first real drives (1 Dec)

### 8.1 Building it (`49a8ce0`)

*"Can we test it on the laptop's webcam for now, not the Pi cam?"*

**`sim/src/rtdms_sim/webcam_pi.py`:**
- The laptop webcam runs the **real face model** (`dms_face.FacePipeline` from `models/face`).
- Its output drives `FakePi.set_driver`, so the **real fusion code** serves `/alert` and
  `/status` on the Pi's ports.
- The sim connects with `--pi 127.0.0.1 --driver-keys`.

**Its own venv, `D:\CARLA\face-venv`:**
- mediapipe 1.2.3 needs numpy 2.x, while CARLA needs numpy < 2, so they can't share a venv.
- It has `models/face` and `fusion` installed, plus `sim` with `--no-deps`.
- The two processes talk only over local HTTP.

**Why not the face model's own `stream.py`:** it imports the Unix-only `resource` module, so
`webcam_pi` drives `FacePipeline` directly. The calibration loader was shared rather than copied
(`face_run_calibration`).

**Mapping from the face model to the driver:**
- `face` = a face is detected.
- `eyes_closed` = the face is present and the eyes are closed (held through a nod since §8.3).
- `drowsy` / `distracted` = the face state.

The phone is **not** detected from the webcam: F2 / F3 (call / texting) and F7 / F8 (watch) stay
on the sim's keys. The real eyes override F1, F4, F5 and F6.

**Calibration:**
- On the first run: look at the screen for 10 s with the eyes open, then close them for 3 s.
- Saved to `models/face/profiles/webcam.json` (gitignored).
- Press `c` in the window, or start with `--calibrate`, to redo it.

**CLI:** `--camera-index`, `--profile`, `--calibrate`, `--host`, `--runtime-port`,
`--camera-port`, `--break-after-s`, `--no-window`, `--log`.

**Window "RTDMS webcam Pi":** the face mesh, a HUD, and a coloured bar with the current alert.

**Checked:**
- 30 fps, ~4.9 ms per frame on the laptop.
- It answers on the Pi's ports.
- 4 new tests; 67 sim tests pass in total.
- The test run calibrated a throwaway profile, which was deleted.
- At one point the camera image was uniform (std 0): the privacy shutter was closed. Later it
  worked.

### 8.2 First live drive (1 Dec 03:22)

*"I wanna test everything now, I have no gamepad, test on keyboard."*
- CARLA, the webcam window and the sim window were started and connected.
- **Seen at once:** looking down at the keyboard read as eyes closed and "drowsy". A lowered
  gaze makes the lids look shut to the face model. This is a known face-model limit (§12).

### 8.3 "I slept and it gave me a drowsiness alert but didn't park" (`c1829bb`)

**Cause, from the code:**
- The face model's blink detector restarts a closure on any untrusted frame.
- The eye channel is untrusted when the head is more than 30° yaw or 25° pitch from the
  calibrated neutral.
- A sleeping head nods forward past the pitch gate. That **reset the 8 s closure count**, so the
  driver only ever reached the drowsy alert.

**Fix: `ClosureHold`.**
- Once a closure is confirmed, it stays closed through blink flicker and a nod.
- It ends when the eyes are seen **open for 0.3 s**, when the **face is lost**, or when the
  **head turns sideways** with the eye channel invalid (for example, checking a mirror).
- So a sideways glance can't make the car take over by mistake.

**`--log`:** a per-frame CSV (line-buffered) in `sim/sessions/webcam_*.csv`, with columns `t`,
`face`, `eye_state`, `eye_valid`, `openness`, `yaw_dev`, `pitch_dev`, `state`, `held_closed`,
`closure_ms`, `pattern`, `emergency`.

**Tests (7 in `test_webcam_pi.py`):**
- the mapping from face output to driver fields;
- the hold survives a nod and a flicker;
- the hold ends when the eyes open, the face is lost, or the head turns;
- it never reports closed without a confirmed closure;
- the phone keys are kept;
- a simulated sleep with a nod reaches `max` and the emergency.

### 8.4 The screenshot: "holding the lane" with the eyes open

**From the per-frame log:**

| Log time | Event |
|---|---|
| 43.6 s | eyes closed, head dropped forward a little |
| 45.0 s | drowsy alert |
| 51.6 s | eyes closed 8 s → `max`: the car took over ("Driver not responding — car is holding the lane") |
| 52.5 s | the eyes opened, ~1 s after the takeover |
| 57 s | the alert fell back to drowsy |

**Why the car didn't park:**
- Under the ladder at the time, the pull-over waited for `emergency`: 10 s more with the watch,
  20 s without.
- Opening the eyes for 1.5 s counts as a response, so the countdown was cancelled. That is
  correct for a driver who wakes up.

**Why it still showed "holding the lane":** only a takeover hands the wheel back (steer with the
eyes open, decision 3). Opening the eyes alone doesn't.

**Why 0 km/h:** in WAITING the car keeps the speed it had at the takeover, capped at 50 km/h.
The car was stopped at that moment.

### 8.5 Decision 5: pull over as soon as the driver stops responding

*"Shouldn't the car park right after I'm not responsive, immediately?"*

**The change:**
- In `reactions.py`, `max` now goes straight to **PULLOVER**.
- `ReactionConfig.pull_over_on_max: bool = True`. The old ladder (`max` holds the lane at
  50 km/h, `emergency` starts the pull-over) is kept behind `pull_over_on_max=False`, and a test
  covers it.
- **The SOS still waits for `emergency`**, so a short doze stops the car without messaging
  anyone.
- Pulling over can still be cancelled by steering with the eyes open.

**Other edits:**
- **HUD banner without the emergency:** "Driver not responding — car is stopping in the rightmost
  lane" / "Open your eyes and steer to take over. No response: SOS next." With the emergency, it
  shows the old EMERGENCY / SOS text.
- **Runner:** a new summary field, `time_unresponsive_to_stopped_s` (stopped minus the `max`
  onset).
- **Report:** the column is renamed "Unresponsive → stopped". The `recover` check now requires
  "pulling over" among the modes.
- **Tests:** `test_reactions.py` expects PULLOVER at `max`.
  `test_first_ladder_holds_the_lane_until_emergency` keeps the old ladder tested.

**Result:**
- The car stops **39.3 s** into the unresponsive scenario instead of ~62 s, which is **21.3 s
  after `max`**: two lane changes from 100 km/h, the move to the edge, and the 2 m/s² stop.
- **The traffic scenario then failed.** Its cars in the right lanes were timed for the old,
  later pull-over, so the car finished before they arrived and nothing tested the gap check.
  They now arrive at 18.1 s, as the pull-over starts. The re-run (2 Dec) passes: the right lane
  was blocked 1.3 s, and the car stopped 22.6 s after `max`.

---

## 9. The 12 scenarios

**Runner setup:**
- A scripted driver at 100 km/h on Town04.
- The fake Pi runs the real fusion code on simulation time.
- In the sleep scenarios the eyes shut at 10 s.
- `--quiet` hides the window; `--out results/runs` saves the JSON.

| Scenario | Driver | Expected | Length |
|---|---|---|---|
| `baseline` | drives normally 5 min | no alert (false-alarm check) | 300 s |
| `distracted` | looks away 8 s | short beep, driver keeps driving | 30 s |
| `drowsy` | drowsy for 30 s | repeated: 80 km/h cap + lane-keep assist | 50 s |
| `phone` | call 15 s, then texting 15 s | continuous: 60 km/h cap + lane-keep assist | 60 s |
| `recover` | eyes shut, wakes and steers at 22 s | pull-over starts at 18 s, then the driver takes the car back | 45 s |
| `unresponsive` | eyes shut, stays asleep | pull-over from 18 s, stopped in the rightmost lane | 75 s |
| `unresponsive_watch` | same, watch worn | same stop; SOS 10 s sooner | 65 s |
| `slump` | eyes shut, slumps out of view at 20 s | still stops in the rightmost lane | 75 s |
| `unresponsive_night_rain` | asleep, `HardRainNight` | stops in the rightmost lane | 75 s |
| `unresponsive_traffic` | asleep, 60 cars, cars placed alongside at 18.1 s | waits for gaps, stops in the rightmost lane | 100 s |
| `weaving` | weaves from 200 s, camera says the eyes are fine | vehicle-only alert, lane-keep assist, no crash | 300 s |
| `weaving_drowsy_eyes` | weaves + drowsy eyes from 200 s | escalates to continuous | 300 s |

### Latest results (2 Dec, 12/12 pass, no collisions)

| Scenario | Alerts (s) | Car (s) | `max` → stopped | Final lane |
|---|---|---|---|---|
| baseline | — | — | — | own lane |
| distracted | short beep 10 | — | — | own lane |
| drowsy | repeated 10 | speed limited 10 | — | own lane |
| phone | continuous 10 | speed limited 10 | — | own lane |
| recover | repeated 11.5, max 18 | speed limited 11.5, pulling over 18, driver took over | — | own lane |
| unresponsive | repeated 11.5, max 18, emergency 38.03 | pulling over 18, stopped 39.27 | **21.3 s** | rightmost, +0.65 m |
| unresponsive_watch | … emergency 28.03 | stopped 39.27 | 21.3 s | rightmost, +0.65 m |
| slump | as unresponsive | stopped 39.27 | 21.3 s | rightmost, +0.65 m |
| unresponsive_night_rain | as unresponsive | stopped 39.27 | 21.3 s | rightmost, +0.65 m |
| unresponsive_traffic | as unresponsive | stopped 40.57; right lane blocked 1.3 s | **22.6 s** | rightmost, +0.66 m |
| weaving | repeated 209.13 | speed limited 209.13 | — | own lane |
| weaving_drowsy_eyes | repeated 209.13, continuous 230 | speed limited 209.13 | — | own lane |

**Driving metrics (good-quality reports):**
- Baseline: SDLP ratio ≤ 1.55, reversal ratio 1.05, no line crossings.
- Weaving: SDLP ratio 1.61, reversal ratio **3.60**, 24 reversals/min, 2 line crossings/min.

**Before decision 5** (the old ladder), for comparison: the car stopped 23.6 s after the
emergency without the watch, and 19.1 s after it with the watch. In traffic, it stopped 30.1 s
after the emergency, with the right lane blocked 11.9 s. In both cases the car was stopped
~62 s into the run.

---

## 10. Realism upgrade (2 Dec, `4242c85`)

*"I want to raise the settings and make the CARLA project more realistic."*

| Change | Before | After |
|---|---|---|
| CARLA quality | `-quality-level=Low` | **Epic**: real shadows, lighting, reflections, detailed vegetation |
| Server window | visible spectator window | `-RenderOffScreen`: the GPU draws only the driver's view |
| Driving window | 1280×720 window | **full screen** at the desktop resolution (`--fullscreen`, via `pygame.display.Info()`) |
| Weather | Town04 default (grey and foggy at Epic) | **ClearNoon** |
| Traffic | none by default | **40 cars** |
| Frame rate | — | the average fps is printed at exit |

**Measured on the RTX 4060 laptop:**
- 28.8 fps at 1920×1080 Epic with 40 cars.
- 29.9 fps with ClearNoon.
- 3.6 GB VRAM; GPU at 47 °C.

**`sim/start.ps1`, one command for everything:**
1. Stops any running sim, webcam Pi or CARLA (one session at a time: the ports and the world are
   shared).
2. Starts CARLA: `-RenderOffScreen -prefernvidia -quality-level=<Quality>`.
3. Starts the webcam Pi, logging to `sim/sessions/webcam_<timestamp>.csv`, or the fake Pi with
   `-FakePi`.
4. Waits for port 2000, then 10 s more, because the port opens before the world is ready.
5. Starts the driving window: `--pi 127.0.0.1 --driver-keys --traffic <N> --weather <W>
   --fullscreen`.

```powershell
.\sim\start.ps1                                    # Epic, full screen, clear noon, 40 cars, webcam
.\sim\start.ps1 -Weather HardRainNight -Traffic 80
.\sim\start.ps1 -Quality Low -Windowed             # 1600x900, for a hot laptop
.\sim\start.ps1 -FakePi                            # no webcam: F-keys play the driver
.\sim\start.ps1 -Stop                              # close everything
```

**Still game-like:**
- The cockpit camera shows a lot of dashboard.
- There is no engine or road sound.
- Town04 is the only map installed; CARLA's detailed maps are a large extra download.

---

## 11. The documentation pass and a broken results table (2 Dec, `ccd81cd`)

*"Did you document all that?"*

Not fully. These were fixed:
- `CLAUDE.md`, the root `README.md` and the top of `sim/README.md` still said the car holds the
  lane when the driver stops responding. They now describe the pull-over at `max` and the SOS
  at `emergency`.
- **`sim/results/scenario_results.md` had been committed with only its title and intro.** The
  new column header contains "→". Python on Windows writes redirected output as cp1252, which
  has no "→", so the report crashed after the intro. `report.py` now writes UTF-8 with
  `sys.stdout.reconfigure(encoding="utf-8")`, and the table was regenerated (12/12).
- The plan note gained the webcam drive, `ClosureHold`, the realism launcher, the new results
  and the looking-down finding. [[Open Items and Next Steps]] gained the looking-down finding.

---

## 12. Findings for the team

1. **Fusion gap (fixed 22 Dec, [[Project Log 2026-11]] D58):**
   - The closure count needed a visible face. Eyes shut, then the face lost **before** the 8 s
     trigger, gave **no alarm at all**. A closure of 1.5 s or more now keeps counting.
   - Once `max` has fired, a lost face is handled.
   - Test: `sim/tests/test_fake_pi.py::test_slumping_out_of_view_before_the_trigger_escalates_on_time`.
2. **A nod reset the closure count** in the face model's blink detector (§8.3). It is fixed in
   the webcam bridge with `ClosureHold`. The Pi had the same reset; fixed
   22 Dec in fusion and `drowsiness.py` (D58), not yet run on the Pi.
3. **Looking down reads as eyes closed:**
   - Seen with the webcam: a glance at the keyboard lowers the lids enough.
   - The 25° pitch gate doesn't catch a glance that barely moves the head.
   - With a pad there is no reason to look down. Check it on the Pi camera.
4. The face pipeline's microsleep rule (> 1.5 s closure) makes REPEATED fire 1.5 s after the
   eyes shut, while `max` needs 8 s. Lane-keep assist covers the 6.5 s in between.
5. **CARLA quirks:**
   - the Tesla's steering curve gives only 70–80 % of the command at speed;
   - batch-spawned Traffic Manager cars mid-session never move;
   - the car snaps to ramp connectors at Town04 junctions.
6. **Honesty note for the report:**
   - In a real car, the steering angle needs the CAN bus (OBD usually doesn't give it), and lane
     position needs a road-facing camera.
   - People drive differently in a sim and with a pad. Use the sim for the reaction chain and for
     relative changes, not absolute accuracy.

---

## 13. Code and tests

`sim/src/rtdms_sim/` (about 3,400 lines):

| File | Lines | Role |
|---|---|---|
| `app.py` | 523 | the window: CARLA sync loop, HUD, keys, `--fullscreen`, fps at exit, crash → Pi, dash cam |
| `camera_view.py` | 330 | the driver-cam panel: MJPEG reader, chips, eyes-shut meter, Calibrate / Reset (§16.4) |
| `dashcam.py` | 191 | 15 s ring of the window, crash clip as an MJPEG AVI (§16.6) |
| `drive.py` | 357 | one tick: Pi → reaction → control → CARLA → metrics → log |
| `runner.py` | 353 | the 12 headless scenarios with a scripted driver |
| `fake_pi.py` | 278 | virtual driver through the real `dms_fusion`, on the Pi's ports |
| `autodrive.py` | 261 | lane geometry, lane and gap checks, car following |
| `driving_metrics.py` | 259 | pure: SDLP, reversals, crossings, TLC, baseline, quality |
| `webcam_pi.py` | 215 | webcam → real face model → fake Pi (face venv) |
| `pullover.py` | 191 | pure: pull-over planner, Stanley steering, speed control |
| `bridge.py` | 187 | reads `/alert` + `/status`, posts `/vehicle` |
| `world_extras.py` | 165 | traffic, weather, GPS, collisions, leftover clean-up |
| `reactions.py` | 148 | pure: alert → car mode, takeover, latching |
| `hud.py` | 138 | overlay |
| `report.py` | 124 | runner JSON → Markdown table |
| `controller.py` | 107 | pad / keyboard → steer, throttle, brake |
| `log.py` | 80 | per-tick CSV |
| `latency.py` | 76 | link latency |

Also: `sim/start.ps1` (launcher), `sim/README.md`, `sim/results/` (runs + table).

**Unit tests (78, no CARLA needed; 71 before §16):**

| File | Tests |
|---|---|
| `test_pullover.py` | 15 |
| `test_reactions.py` | 12 |
| `test_bridge.py` | 11 |
| `test_driving_metrics.py` | 10 |
| `test_controller.py` | 9 |
| `test_fake_pi.py` | 8 |
| `test_webcam_pi.py` | 7 |
| `test_camera_view.py` | 3 |
| `test_dashcam.py` | 3 |

```powershell
cd sim; D:\CARLA\venv\Scripts\python.exe -m pytest; D:\CARLA\venv\Scripts\python.exe -m ruff check src tests
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.runner --all --quiet --out results\runs   # CARLA regression, server running
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.report results\runs > results\scenario_results.md
D:\CARLA\venv\Scripts\python.exe -m rtdms_sim.latency --trials 20
```

**After regenerating the results table,** check that it has rows (see §11).

---

## 14. Branches and merging

| Branch | From | Contains |
|---|---|---|
| `fusion/vehicle-signal` | `main` | `decide(vehicle=...)`, Pi `POST /vehicle` (`924e474`) |
| `sim/carla-sim` | `main` | merges the branch above; all of `sim/`, the docs, the results, this note |

Merge `fusion/vehicle-signal` first, then `sim/carla-sim`. Both are local only.

Before merging, run the Pi suite in Docker; it has not been run, because Docker isn't installed
on the laptop.

---

## 15. What is still open

| Item | Needs |
|---|---|
| Push both branches and open PRs | the user's yes (asked 1 Dec, not answered) |
| Tune the pad's deadzone / expo (first pad drive was 2 Dec) | more driving |
| Run against the real Pi with the buzzer and the watch (the camera ran 2 Dec, §16) | the watch; the buzzer wiring |
| See the crash SOS end to end: sim crash → Pi → app countdown → WhatsApp + SMS to the saved contacts | the new app JS on the phone, the phone linked to the Pi (§16.7) |
| A faster link to the Pi: the laptop on the same phone hotspot (`-Pi 172.20.10.2`) | the laptop's Wi-Fi |
| A crashed vision thread on the Pi should end the process so systemd restarts it (§16.5) | a Pi runtime change |
| Measure eyes shut → buzzer → car reaction on video (60 fps phone, 5× per driver) | the hardware |
| Volunteer sessions (10–20 drivers, protocol in `sim/README.md`), then calibrate the vehicle thresholds | people |
| Fusion gap: face lost before the 8 s trigger → no alarm | **fixed 22 Dec** (D58) |
| Check the nod reset and the looking-down issue on the Pi camera | the Pi camera |
| Break reminder → rest area | optional; banner only today |
| Realism: less dashboard in the cockpit view, sound, another map | optional |

---

## 16. The real Pi, the crash SOS, the driver cam and the dash cam (2 Dec)

### 16.1 Reaching the Pi

*"Raspberry Pi is here, I want to test on it and on the mobile app, make sure everything is
working, the messages after collision, everything."* The user chose:
- fix Tailscale;
- real messages go to **my saved contacts**;
- the crash path is **sim crash → Pi → app**.

**The network:**
- The Pi is `khalifa@100.113.107.122`, shared into this tailnet.
- It sits on a **phone hotspot**: wlan0 `172.20.10.2/28`, gateway `172.20.10.1`.
- The laptop reaches the home router by Ethernet.

**Getting through:**
- **Tailscale on the laptop was stuck in `NoState`**, twice. Restarting the service didn't help.
  Starting the tray app `C:\Program Files\Tailscale\tailscale-ipn.exe` did.
- At first the only path was the DERP relay in Frankfurt: 137–670 ms, and flaky. The Pi's MJPEG
  stream timed out over it, so the first driver-cam tests used webcam mode.
- Later the same day, Tailscale found a **direct path (40 ms)** and the stream ran at about 8 fps.

**Node.js** 26.14.0 is installed machine-wide with `winget`; there is no per-user installer. An
old PowerShell needs its PATH refreshed before `npx` will run.

### 16.2 What runs on the Pi

**The service:**
- User unit `rtdms-pi-user`: `~/rtdms/.venv/bin/rtdms-pi --camera --rotate 180
  --stream-port 8080 --ble --buzzer none --port 8090`.
- Restart it with `systemctl --user restart rtdms-pi-user`; no sudo needed.

**Where the code lives:**
- `fusion` and `pi` are installed from `~/rtdms-pi`.
- The camera code is in `~/rtdms/distraction`; `~/rtdms-pi/models/distraction/scripts` is a
  symlink to it.
- **The Pi's `stream.py` and `hybrid.py` match no git commit**, because they were edited on the Pi.

**This deploy** followed the rule: backup first, md5 checks after.
- Backup: `~/rtdms-pi/.bak-20261202-034235/code.tgz`.
- Copied from this branch, md5 matching: the fusion `__init__.py`, `http_debug.py`, `runtime.py`
  and `state.py`.
- `payloads.py` was **patched in place**, only the `emergency` line. The Pi's copy carries a
  Pi-only `ack_age_s` field that copying would have lost.

### 16.3 Crash → Pi → phone SOS (`325cfeb`, contract 1.6, CR-VEHICLE-CRASH)

| Step | Where | What |
|---|---|---|
| 1 | `sim/app.py` | a collision with impulse > 2000 N·s calls `bridge.report_crash()` |
| 2 | `sim/bridge.py` | sends `{..., "crash": true}` on `POST /vehicle` at once, and in every report for 5 s |
| 3 | `pi/http_debug.py` | `vehicle_report` accepts an optional bool `crash`; any other value is a 400 |
| 4 | `fusion` | `vehicle.crash is True` → `MAX`, reason "vehicle crash", `emergency = "crash"`; **this bypasses the quality gate** |
| 5 | `pi/payloads.py` | the alert carries `emergency: "crash"`, the same way it carries `"unresponsive"` |
| 6 | `contracts/pi-link` | `alert.schema.json` enum `["unresponsive","crash"]`; CONTRACT.md 1.6, approved by the user on 2 Dec; `health.contract` stays 1 |
| 7 | app `parse.ts` / `types.ts` | `emergency?: 'unresponsive' \| 'crash'`; unknown values are dropped |
| 8 | app `unresponsive.ts` | `triggerSos('crash')` for a crash, `'unresponsive'` otherwise |
| 9 | app `emergency.ts` | the incident time is the Pi alert's time, for both kinds |

The phone then runs the normal SOS:
1. a countdown;
2. WhatsApp through the relay, plus an SMS with no link;
3. the text starts "SAHI crash alert…".

**Demo mode never sends real messages.**

**Tests added:**
- `fusion/tests/test_vehicle.py::test_vehicle_crash_is_an_emergency_at_once`;
- `pi/tests/test_vehicle_input.py::test_crash_report_raises_the_crash_emergency_then_clears`;
- a bridge test;
- app tests in `unresponsive.test.ts` and `episode.test.ts`.

**Checks that already failed before this change.** These were verified on a clean worktree at
`af80167`; this change did not cause them:
- in the app: `tsc`, `eslint` and 2 jest suites;
- on the Pi side: 20 Windows-only test failures and 3 ruff errors.

### 16.4 The driver-cam panel (`f0db7aa`)

*"I want to put the stream on CARLA on the side … make it creative, and add a reset button and a
calibration button."*

**The panel** (`camera_view.py`) is a glass panel on the right of the driving window:
- The camera's `/stream.mjpg` is read by a background thread, `MjpegReader`. The newest frame
  wins, and it reconnects on its own.
- A pulsing LIVE dot shows the stream's fps; viewfinder corners frame the picture; the panel
  glows in the alert's colour.
- Chips show **FACE**, **EYES** and **ALERT**.
- An **eyes-shut meter** fills up to the 8 s pull-over.

**The buttons:**
- **Calibrate** (K, pad Square) sends `POST /calibrate` to the camera. An overlay follows
  `drowsiness.calibration_step` from `/status`.
- **Reset** (R, pad Options) resets the car.

**Modes:**
- The webcam Pi and the fake Pi serve `/stream.mjpg` and `POST /calibrate` too, so the panel
  works in every mode. `--no-cam` hides it.
- `.\sim\start.ps1 -Pi <address>` (`0bca76c`) drives against the real Pi and skips the webcam.

### 16.5 The Pi camera was dead: an empty eye crop

*"Please connect to the Pi and test the cam."*

**Symptoms:**
- `/stream.mjpg` sent its headers and closed at once, even on the Pi itself.
- `/status` kept answering, but its `fps: 22.5` never changed.
- `/health` said `camera: lost`, with face and distraction at `error`.

**Cause**, from the journal:
- At 04:05 Pi time, the vision thread died in `hybrid.py`.
- `cv2.resize` got an **empty ear crop** (`!ssize.empty()`). That happens when the face sits at
  the edge of the frame.
- The pipeline loop then ended, so the stream handler's `while shared.running` loop ended at once.
- **The service stayed `active`**, so systemd never restarted it.

**Fix:**
- An empty ear crop is skipped. The phone-at-ear score is then unknown, never a guess.
- An empty upper-body crop counts as no face.
- Valid frames behave exactly as before.

**Where it was applied:**
- **On the Pi:**
  - backup `hybrid.py.bak-20261202` (md5 `ded9fec6…`);
  - the patched file has md5 `c27bd13d…`;
  - after a service restart: 30 fps, `camera: ok`, and the stream sent 300 KB in 3 s on the Pi
    itself.
- **In git:** the same guard in `models/distraction/scripts/hybrid.py`.

**Still open:** when the vision thread crashes, the process should end (or the runtime should
restart the thread), so that systemd brings the camera back by itself.

### 16.6 The dash cam

*"Make it like a dash cam too: buffer the last 15 seconds; if an accident or a collision happens,
save it on the D drive so I can see it."*

**Recording** (`dashcam.py`):
- Every frame, after everything is drawn (driving view, HUD, banner, driver cam), the window is
  scaled to 960 px wide, at up to **15 fps**.
- An encoder thread turns each frame into a JPEG with pygame.
- The ring keeps the last ~21 s, about 20 MB.
- When the queue is full, a frame is dropped rather than slowing the driving loop.

**Saving:**
- **A hard crash** (the same > 2000 N·s that reaches the Pi) or the **V** key marks the moment.
- **5 s later**, the clip from 15 s before to 5 s after is written to
  **`D:\RTDMS-dashcam\crash_<date>-<time>.avi`**; a V press saves as `manual_…`.
- Pressing Esc during those 5 s still writes the clip.

**Format:**
- **MJPEG in AVI, written with the standard library** (`write_avi`, about 30 lines). The sim venv
  has no OpenCV, and installing it wasn't needed.
- The clip's fps is the real capture rate.
- It plays in Windows Media Player and VLC, and OpenCV decodes every frame.

**On screen:**
- A blinking **DASH CAM** badge above the status panel. After a crash it reads "saving crash clip
  in N s".
- A green toast with the saved path.

**Options:** `--dashcam DIR` (default `D:\RTDMS-dashcam`) and `--no-dashcam`.

**A bug the unit test caught:** with an exact 1/15 s interval, float rounding dropped a 30 Hz loop
to 10 fps. The interval check now has 10 % slack.

### 16.7 First drive against the real Pi (2 Dec, ~18:29)

**Setup:** `.\sim\start.ps1 -Pi 100.113.107.122`, Epic, 40 cars, **PS4 controller**.

**What happened:**
- The driver cam showed the Pi's IR view at 7.8–8.6 fps over Tailscale, with FACE yes and EYES
  open.
- The user hit a guardrail. The banner showed "Collision detected", and the real Pi raised
  **DMS `alert=max`**.
- The dash cam saved `D:\RTDMS-dashcam\crash_20261202-182951.avi`: 275 frames, 13.8 fps, 20 s,
  21 MB.

**Not confirmed: whether the phone got the crash SOS.**
- The Pi's log showed no phone (BLE) connection.
- The phone still runs the old app JS, which doesn't know `crash`.
- Next: load the new JS (Metro from this laptop), link the phone, and crash again.

### 16.8 Can the car be driven from an iPhone?

The user asked this the same day. **It isn't built, but it's possible:**
- The sim could serve a small web page on the LAN with touch controls: steer, throttle, brake.
- It would open in Safari on an iPhone on the same network.
- Steering by tilting the phone needs HTTPS, because iOS asks for motion permission only over
  HTTPS.

The PS4 pad gives finer control.
