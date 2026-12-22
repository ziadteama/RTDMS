# RTDMS — Real-Time Driver Monitoring System

> **New agent, about to dev or explore options?** Read [Agent Guide.md](Agent%20Guide.md) first —
> how to gather context, this repo's structure/conventions, and how to handle delegation,
> verification, and Pi access without repeating mistakes already paid for once.

B.Sc. Final Year Project, Arab Academy for Science, Technology and Maritime Transport,
College of Engineering and Technology, Computer Engineering Department. Report dated May 2026
(Project 1 complete; this repo starts Project 2 — the implementation phase).

Team: Omar Khalifa, Youssef Medhat, Ziad Hesham/Teama, Malek Ahmed, Omar Deyaa.
Supervisor: Dr. Emad Elsamahy.

Full parsed source report: `.firecrawl/DMS_FINAL_REPORT.md` (gitignored, regenerate from
`C:\Users\ziadt\Desktop\GradProject\DMS_FINAL_REPORT.docx` via `firecrawl parse` if missing).
Other related docs live in `C:\Users\ziadt\Desktop\GradProject\` (business model, SWOT, literature
survey, dataset selection/collection, user stories & requirements, stakeholders & use-cases, etc.)
— not yet pulled into this repo.

**This repo is also an Obsidian vault** (`.obsidian/` at root — open the repo root in Obsidian).
The full report is transcribed section-by-section, verbatim, into `Report/` with wikilinks between
related sections; start at [Home.md](Home.md). Coverage verified against the source (every Table/
Figure reference and every heading present) — see `Home.md` → "Report — full coverage". A
`bases/Report Sections.base` gives table views over all report notes.

## What it is

A vision + physiological driver monitoring system detecting drowsiness, gaze deviation/distraction,
and phone usage in real time, with heart-rate/HRV as a confirming physiological signal, escalating
to buzzer + vibration alerts. Designed for integration into a V2C Smart Dash Camera. Positioned as
B2B: OEMs, commercial fleets, logistics, public transport operators.

## Problem it addresses

~1.19–1.3M global road deaths/year; drowsiness implicated in 3–30% of crashes; in Egypt, 5,260 killed
/ 76,362 injured in 2024 road accidents (CAPMAS), ~64% attributed to human factors. Sleepy drivers'
HR drops ~9%. Phone distraction takes eyes off road long enough to travel significant distance
unaware at highway speed.

## Objectives (SMART, from Project 1)

- Eye closure / PERCLOS via camera on Raspberry Pi: <1s latency, ≥85–90% accuracy, alert if eyes
  closed beyond 2–3s threshold.
- Gaze/head pose tracking: flag off-road gaze >2s, ≥85–90% accuracy, buzzer on threshold breach.
- Phone-usage detection (AI image classification): ≥85–90% accuracy, alert within 1s.
- Heart rate / HRV (wearable, MAX30102): stable BPM acquisition, sustained-trend detection,
  confirms/escalates vision-triggered alerts.
- End-to-end alert latency target: <500ms overall system, <100ms Pi↔wearable Bluetooth trigger delay.

## System architecture

Raspberry Pi–centered. Two sensing subsystems feed an AI decision-fusion stage that drives alerts:

1. **Behavioural (vision) subsystem** — camera → calibration (position/posture/lighting) →
   preprocessing (resize, normalize, stabilize, denoise) → feature extraction (facial landmarks, eye
   state/closure duration, gaze direction, head pose, phone presence) → AI models (drowsiness,
   attention, distraction/object detection).
2. **Physiological subsystem** — wearable HR sensor → signal conditioning/preprocessing → features
   (HR level, spikes, deviation from baseline, HRV) → stress/fatigue model.
3. **AI processing & decision fusion** — combines behavioural + physiological model outputs to
   reduce false alarms vs. single-source systems; produces a risk level.
4. **Alert generation** — buzzer + vibration, severity-graded:
   - Normal → no buzzer
   - Short distraction / mild gaze deviation → short intermittent beep
   - Long eye closure / repeated drowsiness → repeated buzzer + vibration
   - Phone usage / severe distraction → continuous buzzer
   - Combined behavioural+physiological risk → maximum alert + strong vibration

Non-functional: <500ms end-to-end latency; ≥85% vision accuracy across lighting; operating range
−10°C to 50°C; low power; privacy-first — local/edge processing only, no cloud, no persistent
biometric storage; secure local interfaces (I2C, CSI) rather than networked comms.

## Selected hardware (final BOM)

| Component | Choice | Est. price |
|---|---|---|
| Edge compute | Raspberry Pi 5 (8GB) | 13,000 EGP |
| AI accelerator | Raspberry Pi AI HAT+ 26 TOPS (Hailo-8) | 8,750 EGP |
| Camera | Pi IR camera 5MP 160° | 1,050 EGP |
| Wearable sensor | MAX30102 (PPG, HR/SpO2, I2C) wristband | 95–520 EGP |
| **Total** | | **~22,895–23,320 EGP** |

Alerting: buzzer + vibration motor, timestamped local event log, optional dashboard.

## Software stack

Python, OpenCV, MediaPipe Face Mesh (EAR/PERCLOS, gaze, head pose — fast + accurate per literature),
YOLOv5 (phone/object detection), Random Forest / SVM for HR/HRV fatigue classification, CVAT/Roboflow
for annotation.

## Datasets (Project 1 selection)

| Dataset | Use |
|---|---|
| UTA-RLDD | Drowsiness/PERCLOS training (60 subjects, real-life progressive drowsiness) |
| AUC Distracted Driver | Phone-use & distraction classification (normal + 9 classes) |
| MRL Eye Dataset | Eye closure/PERCLOS (84,898 images, incl. IR) |
| DG-Unicamp | Gaze tracking / head pose (gaze-zone annotations) |
| WESAD | Physiological fatigue/stress support (15 subjects: neutral/stress/amusement) |

Also reviewed but not selected as primary: CEW, Drive&Act, NDS.

Custom data-collection plan: 10–20 volunteer drivers, varied age/gender/eyewear, Pi Camera Module v3
or IR module at 1920×1080/30fps mounted beside the right door; consent-based; labeled with
CVAT/LabelImg/Roboflow; augmentation via rotation/blur/noise/contrast variation.

## Ethics

Local/edge-only processing of video, landmarks, gaze, HR — nothing stored persistently or sent over
Wi-Fi/Bluetooth to the cloud. Secure local interfaces only. Consent + transparency + ability to
disable monitoring. Fairness: must be evaluated across age/gender/skin tone to avoid biased accuracy.
Alert tuning must avoid false-alarm fatigue. Framed as a driver-assistance tool, not autonomous
safety — driver retains responsibility. Requires continuous post-deployment validation.

## Business framing (SWOT/PESTLE highlights)

- **Strengths**: multimodal (behavioural+physiological) reduces false positives vs. single-sensor;
  real-time; personalizable to baseline HR.
- **Weaknesses**: HR sensor motion/contact sensitivity; camera lighting sensitivity; compute demands;
  possible false alarms.
- **Opportunities**: rising regulatory push for ADAS/safety systems, fleet cost-reduction demand.
- **Threats**: incumbent automotive safety vendors, privacy regulation, hardware cost, driver
  resistance to monitoring.
- Go-to-market: B2B — OEMs, fleets, logistics, public transport (not aftermarket-first).

Commercial benchmark set: Smart Eye AIS, Seeing Machines Guardian Gen 3, Cipia Fleet Sense, Jungo
VuDrive, oToBrite Vision-AI DMS, Valeo DMS, Netradyne Driver-i, Motive AI Dashcam — none publish
pricing; used as functional/feature benchmarks only (full comparison matrix in the source report,
§4.2.2).

## Feasibility & top risks (§4.4)

Face obstruction (sunglasses/masks), false alarms, missed detection, HR sensor noise, real-time
processing delay, hardware headroom, driver-alert fatigue, integration complexity, privacy — all
rated with mitigations in the report; overall assessed as feasible with staged validation.

## Phase Two plan (this repo's actual scope)

1. **Hardware assembly & integration** — Pi 5 + AI HAT+ 26 TOPS; camera mounted cabin-right; wearable
   bracelet w/ MAX30102; Bluetooth link target <100ms trigger delay.
2. **Model training & edge optimization** — MediaPipe Face Mesh (EAR), YOLOv5 (phone detection),
   Random Forest/SVM (HR/HRV fatigue classification); target <500ms end-to-end latency.
3. **Custom data collection & annotation** — 10–20 drivers, CVAT/Roboflow labeling, augmentation.
4. **Sensor fusion & alert logic** — HR/HRV cross-verifies vision cues; buzzer/voice alert within 1s;
   emergency escalation protocol (GPS-based nearest-hospital contact on prolonged unresponsiveness —
   new in Phase 2, beyond Project 1's original scope).
5. **Validation & final prototype testing** — accuracy benchmarking vs. 85–90% targets, environmental
   stress testing (−10°C to 50°C, day/night), final self-contained offline privacy-preserving unit.

## Code layout (Project 2)

Monorepo. See [README.md](README.md) for the full map and `models/README.md` for the conventions a
new model must follow (including **ownership zones for parallel work**).

**Branching (all agents):** trunk-based + zone prefixes — see `.cursor/rules/git-branching.mdc`
(`face/<topic>`, `physio/<topic>`, `phone/<topic>`, `docs/<topic>`, …). Do not commit model code on `main`.

**Product Docs (all agents):** `Product Docs/` is the source of truth for scope, requirements (FR/NFR/AC ids),
design and decisions (ADRs); every PR cites the ids it touches and updates those docs in the same PR —
see `.cursor/rules/product-docs.mdc` and `.github/pull_request_template.md`.

**Pi performance (all agents):** always prioritize concurrent Raspberry Pi pipeline cost — see
`.cursor/rules/pi-performance-pipeline.mdc`.

- `models/physiology/` — HR/PRV fatigue inference from wrist PPG. **Implemented** (replay pipeline;
  hardware + trained artifact pending). Python 3.11, strict mypy, Docker-verified. Adopted
  2026-08-28 from `Z:\Programming\Grad\HR&HRV` (standalone repo `ziadteama/HR-HRV`, commit
  `3339d58`); stray unrelated files (a physics-textbook audit, two mockup PNGs) were dropped in the
  copy. Notes: [Subsystems/Physiology Subsystem.md](Subsystems/Physiology%20Subsystem.md).
  **Pivot 2026-11-23:** heart rate is *not* a fatigue detector (MPD-DF: no gain beyond drive
  time). Live roles are vital signs + a quality gate; the fatigue score is shadow only. The Garmin
  FR265 is the wearable and the wrist vibration. Plan and sync design:
  [Subsystems/Physiology New Approach.md](Subsystems/Physiology%20New%20Approach.md).
- `models/face/` — EAR / blink / PERCLOS / gaze / head pose from one MediaPipe inference.
  **Implemented** (core suite + demo `run.py`). Adopted 2026-09-20 from
  `github.com/youssefmedhat4/dms-face` commit `65e3afd`. Phone detection stays a future
  `models/phone/` so YOLO work does not collide with face work. Notes:
  [Subsystems/Face Subsystem.md](Subsystems/Face%20Subsystem.md).
- `models/phone/` — phone + eating distraction classifier for fusion. **ONNX wired** (Safe-Drive-TN
  State Farm weights + 10→3 collapse; Pi concurrent bench pending; AUC deferred). Notes:
  [Subsystems/Phone Subsystem.md](Subsystems/Phone%20Subsystem.md). Superseded for the IR camera by
  `models/distraction/` (kept, not deleted).
- `models/distraction/` — IR-camera distraction: YOLO26n phone / drink / food detector trained on
  gray (IR) images + face mesh + YOLO26n-pose rules → phone, texting, drinking alerts (eating
  unsupported). **Release models shipped** in git (NCNN FP32 default, INT8, ONNX). **v2 runs on the
  Pi**: an action classifier on a face-mesh crop + phone-at-ear / phone-in-lap checks (three INT8
  NCNN models in `models/distraction/models/action_v2/`, `scripts/stream.py --hybrid`) for call and
  texting alerts. Notes:
  [Subsystems/Distraction Subsystem.md](Subsystems/Distraction%20Subsystem.md).
- `fusion/` — `decide()` → alert patterns; accepts the IR pipeline's debounced `call` / `texting` flags;
  now runs per frame inside `pi/`. Thresholds still fixed; GPIO buzzer is wired in `pi/`. Branch
  `fusion/vehicle-signal` adds a `vehicle` (driving-behaviour) input that may alert on its own.
- `app/` — **Sahi**, the driver's Android app (Expo SDK 58, React Native, TypeScript strict, dev
  build + a local Kotlin module for SMS / call / background sensors). **An end-user product, English
  only**: tabs Drive / Trips / Settings, hidden Diagnostics. Runs on a real phone (realme GT 6T) and
  has talked to the Pi's camera server; SOS = WhatsApp first via the relay + link-free SMS (**changing, 2026-12-21:** no WhatsApp; SOS = SMS + cloud push — see [Subsystems/Sahi 1.0 Build Plan.md](Subsystems/Sahi%201.0%20Build%20Plan.md)). Bluetooth
  transport (BLE first, HTTP fallback, dev open pairing) merged and partly checked on the phone;
  Wi-Fi-only-for-video and UI polish not built. Gates:
  `cd app && npx tsc --noEmit && npx eslint . && npx jest`. Notes:
  [Subsystems/Mobile App.md](Subsystems/Mobile%20App.md), [Mobile App End-User Scope](Subsystems/Mobile%20App%20End-User%20Scope.md), code docs in `app/docs/`.
- `pi/` — **Pi runtime** (per-frame fusion, buzzer patterns, Bluetooth phone service, incident
  recording, hotspot and systemd scripts, health/settings). Merged; 207 Docker tests. **The Bluetooth
  part runs on the Pi** (user service `rtdms-pi-user`, dev open mode, bench numbers in the Phone-Pi
  Link note); camera, buzzer and hotspot parts never run on the Pi. Notes: [Subsystems/Pi Runtime.md](Subsystems/Pi%20Runtime.md).
- `relay/` — **SOS relay** (**WhatsApp retired 2026-12-21**; to be rebuilt as the cloud SOS + push service): Node service that sends the crash SOS over WhatsApp (unofficial
  Baileys library, ban risk accepted by the user). Verified end to end with real messages. Notes:
  [Subsystems/WhatsApp SOS Relay.md](Subsystems/WhatsApp%20SOS%20Relay.md).
- `sim/` — **CARLA driving simulator** on the laptop (CARLA 0.9.16 at `D:\CARLA`, venv
  `D:\CARLA\venv`): the driver drives with a PlayStation pad while the real hardware watches.
  The car reacts to the Pi's `/alert` (speed caps + lane-keep assist; when the driver stops
  responding, eyes shut 8 s, it pulls over into the rightmost lane and stops; the SOS waits for
  EMERGENCY); driving
  behaviour (SDLP, steering reversals, line crossings) goes back to fusion via `POST /vehicle`.
  **All 6 phases built** (branch `sim/carla-sim`, merges `fusion/vehicle-signal`); 12/12 headless
  CARLA scenarios pass; not yet run with the real Pi / camera / pad. `--fake-pi` runs the real
  fusion code without hardware; webcam mode (`rtdms_sim.webcam_pi`, venv `D:\CARLA\face-venv`)
  runs the real face model on the laptop webcam. `sim/start.ps1` starts it all (Epic, full
  screen). Run with `python -m rtdms_sim.app`, not an `.exe` (App Control).
  Plan, decisions, results: [Subsystems/CARLA Driving Simulation Plan.md](Subsystems/CARLA%20Driving%20Simulation%20Plan.md).
  Full build history: [Subsystems/CARLA Simulator Build Record.md](Subsystems/CARLA%20Simulator%20Build%20Record.md).
  Reference docs (modules, thresholds, run modes, tests): [Subsystems/CARLA Simulator Docs/CARLA Simulator Docs.md](Subsystems/CARLA%20Simulator%20Docs/CARLA%20Simulator%20Docs.md).
- `contracts/` — `pi-link/` (phone↔Pi GATT layout, JSON Schemas, fixtures, `validate.py`) and
  `sos-relay/` (app↔relay API). Coordinator-owned; change only through a CR on the coordination board.
- Where things stand and what is next: [Subsystems/Open Items and Next Steps.md](Subsystems/Open%20Items%20and%20Next%20Steps.md);
  decisions and lessons: [Subsystems/Project Log 2026-11.md](Subsystems/Project%20Log%202026-11.md);
  how the agents work: [Subsystems/Orchestration Playbook.md](Subsystems/Orchestration%20Playbook.md).
- Wearable firmware: not yet created.

Verify physiology with `cd models/physiology && docker compose run --rm verify` (Docker is
canonical — no Python 3.11 on this machine).

Verify face with `cd models/face && docker compose run --rm verify` (or
`pip install -e ".[dev]" && pytest`).

Key invariants across models: models emit scores + quality, **fusion owns alert decisions**; bad
input yields null / `UNAVAILABLE` output, never a guess; quality gates outputs but is never a model
feature; training deps stay out of the runtime path; resource budgets are validated with all models
running concurrently on the Pi.

## Repo skills available

All in `.claude/skills/` (sources and commits: `.claude/skills/SOURCES.md`).

Copied from `Z:\Plegmo\.agents\skills\`:
- `obsidian-bases`, `obsidian-cli`, `obsidian-markdown` — Obsidian vault/notes tooling
- `faithful-brief` — lossless delegation-brief writing/verification against source plans
- `find-skills` — discover/install more skills via the Skills CLI
- `ponytail` — minimal/YAGNI-biased coding discipline (default "full" intensity)

For the mobile app (`app/`), from `expo/skills`, `emilkowalski/skills`, `callstackincubator/agent-skills`:
- `expo-design-system`, `expo-native-ui`, `expo-ui` — tokens and components, platform styling, `@expo/ui` native controls (load first for UI work)
- `expo-animation`, `gestures` — motion and gestures (every animation); `review-animations`, `improve-animations` — motion review / audit; `apple-design` — motion and feedback principles
- `codex-delegate`, `agy-delegate` — hand implementation to Codex / Antigravity and review the diff yourself; `ui-ux-pro-max` (design guidance and design-system generator), `wireframe-spec` (wireframe specs), `obsidian-documentation` (vault docs); `competitive-brief`, `competitor-analysis` — competitor studies
- `taste-design` (Google Stitch DESIGN.md anti-generic standards), `impeccable` (design critique/polish; its launcher downloads a verified binary from GitHub releases on first run) — use to avoid generic AI-looking UI
- `expo-router`, `expo-project-structure`, `expo-data-fetching`, `expo-dev-client`, `expo-module` — navigation, layout, data loading, dev builds, native modules
- `react-native-best-practices` — FPS, re-renders, bundle size (before finishing app work)
