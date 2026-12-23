---
title: Sim Architecture
tags:
  - sim
  - carla
  - architecture
status: current
updated: 2026-12-20
up: "[[CARLA Simulator Docs]]"
source_files:
  - sim/src/rtdms_sim/app.py
  - sim/src/rtdms_sim/drive.py
  - sim/src/rtdms_sim/bridge.py
  - sim/src/rtdms_sim/reactions.py
  - sim/src/rtdms_sim/dashcam.py
  - sim/src/rtdms_sim/replay_clips.py
  - pi/src/rtdms_pi/http_debug.py
  - fusion/src/dms_fusion/__init__.py
---

# Sim Architecture

Back to [[CARLA Simulator Docs]].

> [!warning] Uncommitted
> The sound, explanation and keep-right paths, and the dash cam split into a live driver channel
> and replayed road clips, are in the working tree only (20 Dec). See [[Module - sound]],
> [[Module - explain]], [[Module - replay_clips]].

## Layers

The code keeps the decisions in pure modules (no CARLA, no pygame) so they can be unit-tested.
CARLA and pygame stay at the edges.

| Layer | Modules | Imports CARLA? | Imports pygame? |
|---|---|---|---|
| Pure logic | [[Module - controller]], [[Module - reactions]], [[Module - pullover]], [[Module - driving_metrics]], [[Module - explain]] | no | no |
| Pi link | [[Module - bridge]], [[Module - fake_pi]], [[Module - webcam_pi]], [[Module - latency]] | no | no |
| CARLA side | [[Module - drive]], [[Module - autodrive]], [[Module - world_extras]], [[Module - replay_clips]] | yes | replay only |
| Window | [[Module - app]], [[Module - hud]], [[Module - camera_view]], [[Module - phone]], [[Module - dashcam]], [[Module - sound]] | app only | yes |
| Evidence | [[Module - runner]], [[Module - report]], [[Module - log]] | runner only | no |

## Components

```mermaid
graph TB
  subgraph Laptop
    subgraph AppProc["python -m rtdms_sim.app (CARLA venv)"]
      Pad["Pad / keyboard<br/>app.Pad, keyboard_input"] --> Drive
      Bridge["bridge.PiBridge<br/>poll thread, 10 Hz"] --> Drive
      Drive["drive.Drive.step()"] --> Shaper["controller.InputShaper"]
      Drive --> Machine["reactions.ReactionMachine"]
      Drive --> Planner["pullover.PulloverPlanner<br/>pullover.RightLaneMover"]
      Drive --> Auto["autodrive.AutoDriver, Lights"]
      Drive --> Metrics["driving_metrics.DrivingMetrics"]
      Drive --> Log["log.SessionLog"]
      Drive --> SimW["drive.Sim<br/>(CARLA client, sync mode)"]
      Explain["explain.describe, Announcer, actions"] --> Hud["hud.Hud"]
      Explain --> Sound["sound.Sound"]
      Cam["camera_view.DriverCam<br/>MjpegReader"] --> DashCam["dashcam.DashCam<br/>driver channel"]
      Collisions["world_extras.Collisions"] --> Bridge
    end
    Carla["CarlaUE4.exe<br/>-RenderOffScreen, port 2000"]
    SimW <--> Carla
    FakePi["fake_pi.FakePi + serve()<br/>(in-process with --fake-pi)"]
    WebcamPi["python -m rtdms_sim.webcam_pi<br/>(face venv)"]
  end
  subgraph Pi["Raspberry Pi (rtdms-pi-user)"]
    Runtime[":8090 /alert, POST /vehicle"]
    CamSrv[":8080 /status, /stream.mjpg, POST /calibrate"]
  end
  Bridge -->|"GET /alert, /status"| Runtime
  Bridge -->|"GET /status"| CamSrv
  Bridge -->|"POST /vehicle"| Runtime
  Cam -->|"/stream.mjpg"| CamSrv
  Bridge -.->|"or 127.0.0.1"| FakePi
  Bridge -.->|"or 127.0.0.1"| WebcamPi
```

The alert and camera URLs come from `pi_urls()` (`sim/src/rtdms_sim/bridge.py:196-198`): runtime port
8090, camera port 8080. `POST /vehicle` goes next to `/alert` (`bridge.py:201-203`).

## Per-tick data flow

One tick of `Drive.step()` (`sim/src/rtdms_sim/drive.py:304-412`). The app calls it once a frame at
`--hz` (default 30, `app.py:110`). The runner calls the same function on simulation time.

```mermaid
flowchart TD
  A["raw input<br/>(pad, keyboard or ScriptedDriver)"] --> B["deadzone(stick)<br/>InputShaper.update()"]
  P["bridge.state()<br/>PiState: online, pattern, reasons,<br/>emergency, episode, eyes_open"] --> C
  B --> C["ReactionMachine.update(now, pi, stick, pull_done)"]
  L["AutoDriver.lane()<br/>lanes_to_right, offset, width"] --> C
  C --> D{"mode"}
  D -->|PULLOVER| E["PulloverPlanner.update()<br/>→ AutoDriver.drive()"]
  D -->|WAITING| F["ramp to 50 km/h<br/>→ AutoDriver.drive()"]
  D -->|STOPPED| G["brake 1.0, hand brake"]
  D -->|"NORMAL / CAPPED"| H["driver controls<br/>+ auto_cap() under the cap<br/>+ RightLaneMover if keep_right<br/>+ lane_steer() if hands off"]
  E & F & G & H --> I["car.apply_control()<br/>Lights.set(hazards, blinker)"]
  I --> J["Sim.tick() → camera frame"]
  J --> K["DrivingMetrics.update(Sample)"]
  K -->|"once a second"| M["bridge.send_vehicle(report)"]
  K --> N["StepOut → log_row() → SessionLog"]
```

After `step()` returns, the app (`app.py:527-609`):
1. checks collisions and marks a crash;
2. blits the frame;
3. asks `situation_now()` → `describe()` what to say;
4. feeds `Announcer` → `Sound.say()`;
5. sets the buzzer to the Pi's pattern;
6. draws the gaze frame, driving panel, CAR ACTIONS, status, banner, driver cam, dash cam badge
   and subtitle.

## Sequence: alert → car reaction

The example below is drowsiness or eating / drinking (`repeated`), with your hands off the stick.

```mermaid
sequenceDiagram
  participant Cam as Pi camera + models
  participant F as Pi fusion (decide + AlertPolicy)
  participant B as PiBridge (10 Hz)
  participant D as Drive.step
  participant R as ReactionMachine
  participant M as RightLaneMover
  participant X as explain + sound + hud
  Cam->>F: face state "drowsy" / eating_drinking true
  F->>F: pattern = repeated, reasons
  B->>F: GET /alert
  F-->>B: {"pattern":"repeated","reasons":[...],"episode":n}
  D->>B: state()
  B-->>D: PiState(online, pattern=repeated)
  D->>R: update(now, pi, stick)
  R-->>D: CAPPED, cap 80, lane_assist, keep_right
  D->>M: start(now) on entering CAPPED
  loop every tick
    D->>M: update(now, lanes_to_right, right_lane_clear)
    M-->>D: SIGNAL 2 s → CHANGE (one lane) → WAIT for gap → DONE
    D->>D: auto_cap(v, 80 km/h); lane_steer(lane_shift) when |stick| < 0.15
  end
  D->>X: StepOut
  X-->>X: banner "… - keeping right, max 80 km/h", voice intro, CAR ACTIONS
```

When the driver stops responding (eyes shut 8 s), fusion raises `max` and the machine goes to
PULLOVER. Then `emergency: "unresponsive"` comes 10 s (watch worn) or 20 s (no watch) later. The car
is already stopping by then ([[Sim Car Reactions and Escalation]]).

## Sequence: crash → dash cam → SOS

```mermaid
sequenceDiagram
  participant C as CARLA collision sensor
  participant A as app main loop
  participant DC as DashCam (driver channel)
  participant B as PiBridge
  participant Pi as Pi runtime + fusion
  participant Ph as Phone app
  participant Rc as CARLA recorder
  C->>A: event (frame, other actor, impulse)
  A->>A: impulse > 2000 N·s? (CRASH_IMPULSE)
  A->>DC: trigger("crash") → Moment(t, label, when)
  A->>B: report_crash() → next POST /vehicle has crash: true, every report for 5 s
  B->>Pi: POST /vehicle {..., "crash": true}
  Pi->>Pi: decide(): pattern max, emergency "crash" (report fresh 3 s)
  Pi-->>Ph: alert emergency "crash" (BLE)
  Ph->>Ph: crash SOS countdown → WhatsApp relay + SMS
  A->>A: banner "Collision detected", voice line (5 s)
  Note over DC: 5 s later: driver clip 15 s before + 5 s after → crash_<time>_driver.avi
  Note over A,Rc: When the drive ends (Esc / window close)
  A->>Rc: stop_recorder(); sim.close()
  A->>Rc: render_clips(): replay each moment with front + rear cameras
  Rc-->>A: crash_<time>_front.avi, crash_<time>_rear.avi
```

Sources:
- crash threshold and marking: `app.py:62`, `app.py:534-540`
- crash flag on reports: `bridge.py:115-130`
- Pi validation of the flag: `pi/src/rtdms_pi/http_debug.py:48-53`
- fusion: `fusion/src/dms_fusion/__init__.py:96-102`
- contract 1.6: `contracts/pi-link/CONTRACT.md:157`
- road clips after the drive: `app.py:634-639`, `sim/src/rtdms_sim/replay_clips.py:34-66`

> [!note] The sim does not treat `emergency: "crash"` as its own emergency
> `parse_alert()` sets `emergency` only for `"unresponsive"` (`bridge.py:54`). A crash alert reaches
> the sim as pattern `max`, which is rank 4, so the reaction machine pulls over
> (`reactions.py:113-114`). The SOS itself is the phone's job.

## Threads

| Thread | Where | Why |
|---|---|---|
| `pi-bridge` poll loop | `bridge.py:179-194` | HTTP never blocks the drive loop; `state()` is a cheap locked read |
| MJPEG reader | `camera_view.py:58-102` | keeps only the newest JPEG, reconnects forever |
| Calibrate POST | `camera_view.py:151-162` | the button never blocks |
| Dash cam saver | `dashcam.py:160-178` | writes the AVI off the main thread |
| Voice synthesis | `sound.py:132-134`, `sound.py:173-192` | PowerShell speech runs in the background |
| F-key toggle | `app.py:270-271` | HTTP to a separate fake Pi never blocks |
| Fake Pi HTTP servers + step loop | `fake_pi.py:175-276` | serve `/alert`, `/status`, `/driver`, `/vehicle` |
