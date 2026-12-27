# RTDMS: Real-Time Driver Monitoring System

A driver monitoring system that runs inside the car. A camera and a Raspberry Pi 5 watch the
driver, a wrist sensor follows the heart rate, and a phone app shows every alert and can warn
emergency contacts. B.Sc. Computer Engineering graduation project, AASTMT.

![Sahi, the driver's phone app](app/docs/screenshots/dark-en/05-drive.png)

**What it detects:** closed or tired eyes, looking away from the road, and using a phone.

**How it fits together**

| Part | What it does | Built with |
|---|---|---|
| Vision (`models/face`, `models/distraction`) | Eye closure, gaze, head pose and distraction from an infrared camera | Python, MediaPipe, YOLO |
| Heart rate (`models/physiology`) | Heart rate and variability from a wrist sensor | Python, NumPy, SciPy |
| Fusion and Pi runtime (`fusion`, `pi`) | Decides how strong each alert is, and sends it over Bluetooth | Python |
| Sahi (`app`) | Driver's Android app: live alerts, trips, emergency contacts and SOS | React Native, TypeScript, Kotlin |
| Relay (`relay`) | Backs up the SOS and alerts contacts | Node.js, PostgreSQL, Firebase |

**Status:** a working prototype, not a product. What is still open is listed in
[Open Items and Next Steps](Subsystems/Open%20Items%20and%20Next%20Steps.md).

**Team:** Ziad Teama ([@ziadteama](https://github.com/ziadteama)) worked on the Raspberry Pi runtime,
the Bluetooth service, heart rate and the emergency relay. Youssef
([@youssefmedhat4](https://github.com/youssefmedhat4)) worked on face vision.

---

## For the team

Graduation project monorepo. B.Sc. Computer Engineering, AASTMT. See [Home.md](Home.md) for the
Obsidian vault entry point and [CLAUDE.md](CLAUDE.md) for full project context.

This repo is **both** a code monorepo and an Obsidian vault — documentation lives beside the code
it describes.

## Layout

```
RTDMS/
├─ Home.md                  Obsidian entry point (vault map)
├─ CLAUDE.md                Project context for AI agents
├─ Agent Guide.md           How to gather context, structure, and process conventions
├─ Report/                  Project 1 final report, transcribed section-by-section
├─ Subsystems/              Implementation notes, one per subsystem
├─ bases/                   Obsidian .base database views
├─ models/                  DMS detection models (independent packages)
│  ├─ physiology/           HR/PRV fatigue inference from wrist PPG  [IMPLEMENTED]
│  ├─ face/                 EAR/PERCLOS/gaze/head-pose (MediaPipe)   [IMPLEMENTED]
│  └─ phone/                phone + eating distraction (ONNX @ 5 Hz) [SCAFFOLDED]
├─ fusion/                  Decision fusion (owns alerts)            [RUNS IN pi/]
├─ app/                     Sahi driver phone app (Expo, Android)    [MVP BUILT]
├─ pi/                      Pi runtime (fusion loop, phone link, incidents) [MERGED, not run on Pi]
├─ relay/                   SOS relay: app → WhatsApp (Baileys)      [VERIFIED]
├─ contracts/               pi-link/ and sos-relay/ API contracts    [v1]
├─ sim/                     CARLA driver-in-the-loop sim (laptop)     [BUILT, HW TEST PENDING]
└─ .claude/skills/          Agent skills adopted into this workspace
```

## Components

| Component | Path | Status |
|---|---|---|
| Physiology (HR/PRV, fatigue) | `models/physiology/` | Replay pipeline implemented; hardware + trained artifact pending |
| Face (drowsiness + gaze) | `models/face/` | Core + demo runner; Pi throughput pending |
| Phone / eating distraction | `models/phone/` | ONNX wired from Safe-Drive-TN; Pi concurrent bench pending |
| Decision fusion | `fusion/` | `decide()` maps scores and phone flags → alert patterns; runs per frame in `pi/` |
| Pi runtime | `pi/` | Merged; 154 Docker tests; not run on the Pi yet — [Pi Runtime](Subsystems/Pi%20Runtime.md) |
| SOS relay | `relay/` | WhatsApp SOS server; verified with real messages — [WhatsApp SOS Relay](Subsystems/WhatsApp%20SOS%20Relay.md) |
| Driving simulator (CARLA) | `sim/` | Drive with a PlayStation pad while the Pi watches; the car caps speed and pulls over into the rightmost lane when the driver stops responding; driving behaviour feeds fusion. 12/12 headless scenarios pass; real-hardware run pending — [sim/README.md](sim/README.md), [plan](Subsystems/CARLA%20Driving%20Simulation%20Plan.md) |
| Alert subsystem (buzzer/vibration) | *(GPIO from fusion later)* | Planned — Phase 4 |
| Wearable firmware (ESP32-C3) | *(not yet created)* | Planned — Phase 1 |
| Mobile app — Sahi (React Native) | `app/` | End-user product, English screens with an Egyptian Arabic alert voice; runs on a real phone and talked to the Pi; Bluetooth transport + UI polish pending — [app/README.md](app/README.md), [Subsystems/Mobile App.md](Subsystems/Mobile%20App.md) |

Each model is a self-contained package (`pyproject.toml`, `src/`, `tests/`, `docs/`, Docker
`verify`) so teammates can develop in parallel. Ownership and conflict-avoidance rules:
[models/README.md](models/README.md#ownership--parallel-work).

## Quickstart — physiology

Requires Docker (canonical environment; guarantees the Python 3.11 runtime the package pins):

```bash
cd models/physiology
docker compose run --rm verify     # pytest + ruff + mypy
docker compose run --rm simulate   # 70s synthetic PPG replay
```

See [models/physiology/README.md](models/physiology/README.md) and its
[docs/ARCHITECTURE.md](models/physiology/docs/ARCHITECTURE.md).

## Quickstart — face

```bash
cd models/face
pip install -e ".[dev,bench]"
pytest                             # no camera needed
python run.py --calibrate          # live webcam / Pi camera
docker compose run --rm verify     # canonical gate when Docker is available
```

See [models/face/README.md](models/face/README.md), [START-HERE.md](models/face/START-HERE.md),
and [docs/ARCHITECTURE.md](models/face/docs/ARCHITECTURE.md).

## Documentation convention

Code-level docs (architecture, validation plans, API contracts) live in each component's `docs/`.
Project-level notes, cross-subsystem context, and the report transcription live in the Obsidian
vault (`Report/`, `Subsystems/`). Subsystem notes link to the code docs rather than duplicating
them, so there is one source of truth per fact.
