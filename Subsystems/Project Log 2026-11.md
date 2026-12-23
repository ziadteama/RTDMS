---
title: "Project Log: 21-22 Nov 2026 (decisions, evidence, lessons)"
tags:
  - log
  - decisions
  - project
aliases:
  - Decision log Nov 2026
  - Project Log
status: current
period: 2026-11-21 to 2026-12-02
---

# Project Log: 21–22 Nov 2026

↑ [[Home]] | Where we are and what is next: [[Open Items and Next Steps]] | How the agents work: [[Orchestration Playbook]] | Setup: [[Dev Environment and Test Devices]]

One place that says **what was decided, why, and what evidence exists**. Each row links to the note
that holds the detail. Anything not measured says so. Raw hand-off messages between the agents are
archived in [[Coordination Board 2026-11]].

> [!abstract] State at the end of 22 Nov
> Merged to `main`: Pi runtime (`pi/`), phone↔Pi contract, WhatsApp relay (`relay/`), the Sahi app
> (English only, end-user structure, crash/SOS hardening, relay client) and three always-on rules.
> **Verified on real hardware:** the app installs and runs on a realme GT 6T; the app talked to the
> Pi's running camera server over Tailscale; the relay sent real WhatsApp messages end to end; a
> link-free SMS reached a recipient while the same text with a link did not.
> **Not yet verified:** the Pi runtime (`pi/`) on the Pi, Bluetooth between phone and Pi, the Pi
> hotspot, the crash detector on real motion, and any of it in a moving car.

> [!info] Overnight 22 Nov (01:40–04:30): phone eye calibration
> - **UI sweep and declutter** of every screen (PR #45, implemented by agy, reviewed and gated by MAIN).
> - **Camera server as a service** on the Pi (PR #46): `systemctl --user` unit, restarts on crash; boot start waits for `sudo loginctl enable-linger khalifa`.
> - **Contract v1.1** (PR #47): `phone_calibration` payload; the Pi uses only `closed_ratio` because phone EAR does not transfer across cameras. Detail: [[Eye Calibration]].
> - **Android controls fix** (PR #48): dropdowns squeezed labels into one letter per line on the realme; now a value + choice sheet.
> - **Pi side** (PR #49, docs #50): applied and verified on the running Pi with the fixture (200 + `calibrated (phone)`, poor → 400), test profile removed afterwards, no rollback needed.
> - **App side** (PR #52, docs #51): native `SahiFaceView` (CameraX + MediaPipe face landmarker, same EAR as the Pi), calibration math port, sync to the unit, guided 5-step flow in onboarding and Settings. Gates 520 tests; EAS dev build `00006dd7` compiled. **Not run on the phone yet.**
> - How: Sonnet orchestrators delegating to Codex (quota ran out mid-night), then agy and Claude subagents with cross-review; MAIN re-ran gates before every merge. One jest run showed a single flaky failure that did not reproduce in three reruns.

> [!info] Day 22 Nov (09:40–17:00): first device run, Bluetooth link, relay as a service
> - **Eye calibration run on the realme** (build `00006dd7`): camera preview was black and every check failed; fixed in PR #55 (details under *Bugs*). With build `ba793815` the preview shows the face, the face model reports it at about 10 Hz and the calibration finishes. Sync to the Pi is **not yet verified** (Pi camera server stopped).
> - **Pi camera detached on purpose.** The ribbon is out ("we don't need it for now"), so `rtdms-camera` is disabled on the Pi. The Pi is reached over Tailscale; for a while it was cabled straight into the dev machine and shared its internet (see [[Dev Environment and Test Devices]]).
> - **Bluetooth LE link built end to end** (contract v1.2 #57, Pi #58/#59, app #60/#61): BLE first, HTTP fallback. Pi side runs as the user service `rtdms-pi-user` and advertises `RTDMS-Pi`. Bench from the dev machine met the CPU, memory and alert-latency budgets; command round trip and scan-inclusive reconnect missed (numbers in [[Phone-Pi Link]]).
> - **Dev "open mode" (no code)**: #62/#63/#64. The phone finds `RTDMS-Pi` by scanning and connects with no QR and no token. DEV ONLY. A real pairing mode is planned and tracked in [[Open Items and Next Steps]].
> - **First phone ↔ Pi Bluetooth connection seen:** the Pi listed the phone as an LE central, the Pi's HTTP port was dead, and the app still showed "unit connected" with the Pi's live health (CPU 1 %, 44 °C, 5.14 V, uptime). Link row text on Diagnostics, screen-off behaviour and fallback were **not yet checked**.
> - **WhatsApp relay now a systemd user service** (#65, restart on crash tested with `kill -9`). The saved WhatsApp session turned out to be **logged out (401)**; re-linked the same evening (script `relink-whatsapp.sh`). Boot start needs one sudo step (`loginctl enable-linger`).
> - How: Sonnet orchestrators (Pi, app) delegating to Codex (back after 23:01), agy and Claude subagents with cross-review; MAIN re-ran every gate and merged #45–#65. One orchestrator reported green gates that did not reproduce on the first cold run (see *Lessons*).

## Decisions

| # | Date | Decision | Why | Detail |
|---|---|---|---|---|
| D1 | 21 Nov | Phone↔Pi link is a **hybrid**: Bluetooth LE for alerts, heart data, settings and the crash trigger; Pi Wi-Fi hotspot only for video and clips. **Proposed, not measured.** | Android's no-internet Wi-Fi is fragile; alerts are tiny; dashcams use the same split | [[Phone-Pi Link]] |
| D2 | 21 Nov | Bluetooth tethering rejected as the main link | Apps cannot enable it, too slow for the preview, needs Classic Bluetooth which is off | [[Phone-Pi Link]] |
| D3 | 21 Nov | Android only | Silent SMS and calls need Android; iOS no-internet Wi-Fi is fragile | [[Mobile App]] |
| D4 | 21 Nov | New Pi code lives in a top-level `pi/` zone; shared contracts in `contracts/` | One feature must not touch three zones | `.cursor/rules/git-branching.mdc` |
| D5 | 21 Nov | **One GATT service** (the Garmin one) carries all phone characteristics | `bless` 0.2.6 dropped a second service on 2026-11-08 | `contracts/pi-link/CONTRACT.md` |
| D6 | 21 Nov | Two Sonnet orchestrators (Pi, app) work in parallel through a coordination board; Codex and agy do the coding | Parallel work without collisions; separate quotas | [[Orchestration Playbook]] |
| D7 | 21 Nov | Always-on rule: reuse first, files ≤ 300 lines, named patterns | Avoid piled-up files and duplicated code | `.cursor/rules/code-structure.mdc` |
| D8 | 21 Nov | **The app is English only**: no Arabic, no RTL | User decision | [[Mobile App]] |
| D9 | 21 Nov | **Sahi is an end-user product for the driver, not an admin tool.** Three tabs (Drive, Trips, Settings), hidden Diagnostics | The first design looked like an engineer's dashboard | [[Mobile App End-User Scope]] |
| D10 | 21 Nov | SOS countdown default 45 s (30/45/60), loud from second 0, contacts first, then a 15 s stage before dialing 123 that only auto-dials if the phone stays still | Pixel Watch uses 60 s; Egypt's 123 line has a known fake-call problem | `app/docs/ux/flow-5-sos.md` |
| D11 | 21 Nov | Fusion's `decide()` accepts the debounced `call` / `texting` flags | The IR pipeline already debounces and has no sustained time | `fusion/` |
| D12 | 22 Nov | **SOS SMS carries no link.** Plain coordinates, one part, ≤ 160 chars | Real test: coordinates arrived; the same text with a Maps link did not (cause unconfirmed) | [[WhatsApp SOS Relay]] |
| D13 | 22 Nov | **SOS goes WhatsApp first, SMS as backup**, through a team relay using an unofficial library (Baileys). Ban risk accepted by the user | User preference; SMS stays because WhatsApp needs data | [[WhatsApp SOS Relay]] |
| D14 | 22 Nov | The relay runs on the dev machine for now; the phone reaches it over Tailscale | No public exposure needed for a prototype | [[Dev Environment and Test Devices]] |
| D15 | 22 Nov | APK builds use Expo's cloud (EAS), not a local Android SDK | No JDK or SDK on the dev machine | [[Dev Environment and Test Devices]] |
| D16 | 22 Nov | **Phone measures eye closure, Pi uses the ratio.** The phone sends only `closed_ratio`; the Pi sets `ear_closed = ratio × its own ear_open`. Raw EAR does not transfer between cameras | Different angle, lens and distance | [[Eye Calibration]] |
| D17 | 22 Nov | **Bluetooth first, HTTP fallback.** HTTP stays for video, clips and Tailscale dev testing | User choice; keeps dev testing working | [[Phone-Pi Link]] |
| D18 | 22 Nov | **Pi efficiency first** (user requirement): BLE ≤ 2 % of one core, ≤ 25 MB extra RSS, no idle wake-ups beyond the timers, alert p95 ≤ 300 ms, vision fps drop ≤ 3 % | The Pi also runs the models | `.cursor/rules/pi-performance-pipeline.mdc` |
| D19 | 22 Nov | Contract v1.2 (CR-BLE-RATES): alert on change + 1 Hz keep-alive, status 1 Hz on change + 5 s keep-alive, physio ≤ 1 Hz; phone stale after 3 s; no HTTP polling while BLE is online | D18 | `contracts/pi-link/CONTRACT.md` |
| D20 | 22 Nov | **Dev BLE open mode: no code, for now.** Pairing mode later (Pi accepts the first phone for 2 minutes after a button press; the app stores a server-issued token) | User: "for now make it with no codes… doc that we will make pairing mode later" | [[Phone-Pi Link]] |
| D21 | 22 Nov | The Pi camera stays detached for now; `rtdms-camera` is disabled until the ribbon is back | User | [[Open Items and Next Steps]] |
| D22 | 22 Nov | The WhatsApp relay runs as a systemd **user** service on the dev machine | It was a hand-started process with no restart | [[WhatsApp SOS Relay]] |
| D24 | 23 Nov | **Heart rate is not a fatigue detector.** Live roles: vital-sign check (emergency path) and quality gate; the MPD-DF fatigue score runs in shadow mode (weight 0); fusion never alerts on physiology alone; 2 h drive-time break reminder | MPD-DF: HR 0.76, drive time 0.84, HR on top of time +0.006 | [[Physiology New Approach]] |
| D25 | 23 Nov | **Two clocks:** phone = what time it is (all payload `t` = UTC epoch ms in phone time), Pi monotonic = how long and which came first; watch samples timed from `watch_ms`, not arrival | Payload `t` used three clocks; buffered watch packets were stamped on arrival | [[Physiology New Approach]] |
| D26 | 23 Nov | Pi saves no heart data (research CSV only with `--csv` / `RESEARCH_LOG=1`); phone keeps trip HR on the phone with an off switch and delete-with-trip | Report §4.3; user choice | [[Physiology New Approach]] |
| D27 | 23 Nov | The Garmin FR265 replaces the MAX30102 bracelet and the vibration motor (wrist vibration + "I'm OK"); unresponsive-driver SOS in scope | User | [[Physiology New Approach]] |
| D28 | 23 Nov | **The eating / drinking / food model is not part of fusion** until it is figured out and validated; `decide()` ignores those outputs (test). *Superseded 16 Dec by D52 for the debounced `eating_drinking` flag; raw scores still never alert.* | User | `fusion/` |
| D29 | 23 Nov | **Live demo dashboard** is a separate `demo/dashboard/` server on the Pi (:8000); it reads the camera (:8080) and runtime (:8090) and changes neither | One screen for the audience; no risk to tested code the night before | [[Demo Prep 2026-11-23]] |
| D30 | 23 Nov | The runtime-owned camera draws the face mesh (`--mesh`); no `--profile pi` (the Pi bundle's `pipeline.yaml` already picks LiteRT) | Mesh missing on the product unit; the Pi has no `configs/profiles/` | PR #94 |
| D31 | 23 Nov | Face crop from the full-resolution frame on the Pi (`facemesh.hires_crop`) | Far driver: ~50 px face, 1-2 px eyes; calibration separation 0.054 -> 0.183 | [[Demo Prep 2026-11-23]] |
| D32 | 23 Nov | No phone-classifier gate on drowsiness; the face model's head-angle eye gate is the only one | The gate hid the eyes in 66 % of frames and stalled calibration | [[Demo Prep 2026-11-23]] |
| D33 | 23 Nov | **Texting removed**; head-down is face-model distraction (report: off-road > 2 s); eating and texting are never reported by the v2 classifier | User; texting / eating labels fired on ordinary frames | [[Demo Prep 2026-11-23]] |
| D34 | 23 Nov | Eyes-open reference **frozen at calibration**; no drowsiness verdict until the eyes reopen after a calibration (5 s cap) | Drift 0.12 -> 0.19 in 2 min made relaxed eyes read 45 %; false drowsy alert after calibrating | [[Demo Prep 2026-11-23]] |
| D35 | 23 Nov | Dashboard drinking = 1.5 s mean of the drinking score >= 0.4 (still display only, D28) | The top label flickers drinking/other mid-sip | [[Demo Prep 2026-11-23]] |
| D36 | 30 Nov | **CARLA 0.9.16** driver-in-the-loop simulator on the laptop (`sim/`), not a self-built sim and not CARLA 1.0 | User chose CARLA; 1.0 (UE5) wants 16 GB+ VRAM, the laptop has 8 GB | [[CARLA Driving Simulation Plan]] |
| D37 | 30 Nov | **Driving behaviour may alert on its own** (weaving → REPEATED, departures → SHORT_BEEP); escalates with the camera | User | [[CARLA Driving Simulation Plan]] |
| D38 | 30 Nov | The car stops at the right edge of the **rightmost driving lane**, hazards on; no shoulder search | User | [[CARLA Driving Simulation Plan]] |
| D39 | 30 Nov | **Takeover = steering with the eyes open** (\|stick\| ≥ 0.3 for 0.4 s); a brake alone does not cancel | User | [[CARLA Driving Simulation Plan]] |
| D40 | 30 Nov | **PlayStation pad** through SDL's game-controller layer; keyboard fallback | User | [[CARLA Driving Simulation Plan]] |
| D41 | 30 Nov | Lane-keep assist at REPEATED and CONTINUOUS when the hands are off | Without it the car left the lane in the 8 s before `max` | [[CARLA Simulator Build Record]] §6 |
| D42 | 30 Nov | The car keeps control once it has it: only a takeover hands it back; an offline DMS never starts an action | A dropped link must not drop the car mid-manoeuvre | [[CARLA Simulator Build Record]] §6 |
| D43 | 30 Nov | Driving-behaviour window counts only the driver's own driving; vehicle reports stale after 3 s on the Pi | Assisted seconds pushed the weaving evidence out and the drowsy driver crashed (seen in CARLA) | [[CARLA Simulator Build Record]] §5 |
| D44 | 1 Dec | Webcam mode: the laptop webcam runs the real face model into the real fusion code, own venv (`D:\CARLA\face-venv`) | Test with real eyes before the Pi camera; mediapipe needs numpy 2, CARLA numpy < 2 | [[CARLA Simulator Build Record]] §8 |
| D45 | 1 Dec | **Pull over as soon as the driver stops responding** (`max`, eyes shut 8 s); the SOS still waits for `emergency`; old ladder behind `pull_over_on_max=False` | User: "shouldn't the car park right after I'm not responsive?" | [[CARLA Simulator Build Record]] §8.5 |
| D46 | 2 Dec | `sim/start.ps1`: CARLA at Epic off screen, driving window full screen, ClearNoon, 40 cars | User: "make it more realistic"; ~29 fps at 1080p on the RTX 4060 | [[CARLA Simulator Build Record]] §10 |
| D47 | 2 Dec | **A vehicle crash is an emergency**: `crash: true` on `POST /vehicle` → fusion `MAX` + `emergency: "crash"` (past the quality gate) → the app's crash SOS. Contract 1.6, CR-VEHICLE-CRASH | User: "the messages after collision", path "sim crash → Pi → app"; approved the contract change | [[CARLA Simulator Build Record]] §16.3 |
| D48 | 2 Dec | Driver-cam panel in the CARLA window (Pi / webcam / fake Pi stream, Calibrate and Reset) | User: "put the stream on CARLA … creative" | [[CARLA Simulator Build Record]] §16.4 |
| D49 | 2 Dec | Sim dash cam: 15 s before + 5 s after a hard crash (or V) to `D:\RTDMS-dashcam`, MJPEG AVI written with the stdlib | User: "buffer the last 15 seconds … save it on D drive"; no OpenCV in the sim venv | [[CARLA Simulator Build Record]] §16.6 |
| D50 | 2 Dec | Distraction `hybrid.py`: an empty eye / upper-body crop is skipped (unknown), not passed to `cv2.resize` | It killed the Pi's vision thread; the camera stayed dead with the service `active` | [[CARLA Simulator Build Record]] §16.5 |
| D51 | 2 Dec | **Crash alarm** on the phone (crash / unresponsive countdowns): siren on the alarm stream at full volume, torch strobe, over the lock screen, spoken "Are you OK?" + on-device voice answer (short answers only; "اه" never counts); the **speakerphone call** after the messages is back (first contact by default, 123 or off), 15 s cancellable window | User picked "crash alarm batch" from the improvement list for the new Android phone; the call had been dropped only for the 24 Nov demo | `app/docs/ARCHITECTURE.md`, [[Mobile App]] |
| D52 | 16 Dec | **Eating / drinking alerts** (the IR held-object check's debounced `eating_drinking`, at `repeated`, reason "eating or drinking"); in the sim `repeated` / `continuous` also **keep right** (signal, move lane by lane to the rightmost lane, lane assist holds it) at 80 / 60 km/h; looking away gets a buzzer + spoken "please look at the road" + a flashing frame; every action shown (CAR ACTIONS, subtitle) and spoken (Windows offline speech) | User: drowsy / eating / drinking / phone → right lane, lane assist, 80 or 60; looking away → buzzer and alarm; "audio and visuals … explaining everything" | `sim/README.md` "What the car does" |
| D53 | 22 Dec | **Less heat on the Pi:** phone classifier on 1 thread every 0.15 s (was 4 threads, every frame), camera loop capped at 20 fps, load shed from 72 / 78 °C with the face model always at 16 fps or more; a dead camera thread restarts in place; board health logged to `health.csv` | User: fps is dropping and the Pi is getting hotter. Laptop replay: 292 % of a core before, 53 % after, same two call alerts. Not yet run on the Pi | [[Pi Runtime]] |
| D54 | 22 Dec | **Drinking check uses the IR-4 cup model** (0.7, two crops of the hand) and counts only cups and bottles; food no longer triggers it, so **eating is not detected** (changes the eating half of D52) | SynDD validation: 82 false alarms/h before, 4.6 after; drinking 17/20 before, 19/20 after. Food output was not usable. Not yet run on the Pi | [[Distraction Subsystem]] |
| D55 | 22 Dec | **The phone sends its GPS speed to the unit** (contract v1.7, characteristic 0c). With `--parked-quiet` a parked car gets no phone, drinking or looking-away alerts; closed eyes, drowsiness and emergencies always alert. Off by default | A parked driver may use the phone. Off because desk demos keep the phone still. Unknown speed changes nothing | [[Pi Runtime]], `contracts/pi-link/CONTRACT.md` |
| D56 | 22 Dec | **Watch "I'm OK" now reaches the phone over Bluetooth** (contract v1.8, `physio.ack_age_s`), sent for 10 s after a press | The schema did not list the field, so the unit removed it and the watch could not cancel the phone's SOS countdown. Limited to 10 s because it would push the beat list out of the 240-byte message | `contracts/pi-link/CONTRACT.md` |
| D57 | 22 Dec | **A phone held in the hand can alert the driver** (`--held-phone`): box detector every 0.4 s, 60 % of 5 s at 0.50, sent as `texting`. Off by default | Before, only calls alerted. Reusing `texting` avoids a fusion, contract or app change. Off until frame rate, heat and false alarms are checked on the Pi | [[Distraction Subsystem]] |
| D58 | 22 Dec | **An eye closure keeps counting when the eyes go out of sight.** Shut for 1.5 s or more, then the face is lost or the head tips past the angle limit: the 8 s alarm and the SOS wait run on. It ends when the eyes are seen open for 0.3 s, on "I'm OK", if the camera fails, or if the car is parked. `closure_ms` is now null, not 0, when the eyes cannot be judged | A driver who slumped before 8 s raised nothing. A nodding head reported 0 = "eyes open", which reset the count and could cancel an alarm already running | `fusion/src/dms_fusion/emergency.py` |
| D59 | 22 Dec | **The Sensitivity setting (Low / Normal / High) leaves the app.** The Pi and the contract keep the field so older app builds still work | The Pi stored it but nothing read it, so the control did nothing. Making it work would let a driver weaken a safety alarm | `pi/README.md` |
| D60 | 22 Dec | **The unit reports why it cannot watch the driver** (contract v1.9, no schema change): covered lens, no pictures, no face, or eyes that cannot be judged. The phone turns it into one calm notice after about 10 s, never the buzzer | Silence looked like safety. The covered check looks at a 64x48 copy once a second and only when no face is found: normal pictures score 9.3 or more, the limit is 0.9, a blurred or black one 0.84 or less (100 public SynDD frames, covers made on the computer) | `models/distraction/src/rtdms_distraction/lens.py` |

## Evidence collected

| Claim | Evidence | Status |
|---|---|---|
| App runs on a real phone | realme GT 6T, Android 16, EAS dev build installed over `adb`, bundled from Metro | **verified** |
| App talks to the Pi | Typed the Pi's Tailscale address; the app read the live camera server's `/status` | **verified** (functional only; Tailscale relays, so no latency conclusions) |
| Relay sends real WhatsApp | Smoke test: register → opt-in → test SOS → `delivered`; user confirmed arrival | **verified** |
| Link-free SMS arrives, linked SMS does not | Hand-sent A (coordinates) arrived, B (same + link) did not, same Vodafone recipient | **verified once**; cause (carrier or recipient filter) **unconfirmed** |
| Pi runtime passes its gates | 154 tests, ruff and mypy --strict clean, in Docker on x86 | **verified in Docker only** |
| App passes its gates | tsc, eslint, 398 jest tests, token grep (re-run by MAIN before each merge) | **verified on x86** |
| Bluetooth phone↔Pi, hotspot, Garmin coexistence | Spike tooling written, never run | **not measured** |
| Crash detector on real motion | Replay tests only | **not measured** |
| CARLA sim: the car reacts to fusion and stops in the rightmost lane | 12/12 headless scenarios, real `dms_fusion` in the fake Pi, no collisions; `max` → stopped 21.3 s (22.6 s in traffic) | **verified in simulation** |
| Sim ↔ real Pi runtime link | Real `rtdms_pi` runtime + sim bridge over local HTTP: weaving report → REPEATED; link latency median ~50 ms, p95 ~110 ms | **verified on the laptop**, not on the Pi |
| Sim with real eyes | Laptop webcam + real face model: an 8 s closure reached `max` and the takeover | **verified** (webcam, keyboard) |
| Sim with the real Pi camera and a pad | 2 Dec: Pi IR view live in the CARLA window (~8 fps over direct Tailscale), PS4 pad; a guardrail crash → real Pi `alert=max`; dash cam clip 20 s / 275 frames | **verified**; watch and buzzer **not run** |
| Crash SOS on the phone | Fusion, Pi and app unit tests for `emergency: "crash"` | **built, not seen end to end** (phone ran the old JS, no BLE link at the time) |

## Bugs found by running on a device, and their fixes

| Bug | How it showed | Fix / status |
|---|---|---|
| SMS permission blocked for a sideloaded APK | Android 13+ "restricted settings" dialog | Manual step (Settings → Apps → Sahi → Allow restricted settings). A Play install does not hit it. Onboarding must explain it |
| SOS result said "delivered" for WhatsApp but nothing arrived | The app was in **demo mode**, which used a fake relay answering "delivered" | Fixed in the app (demo sends nothing and says so); Demo switch moved to Diagnostics |
| `npm start` crashed in real mode | Node strip-only mode rejects a TypeScript constructor shorthand; the dry-run smoke test never loaded that file | Start flag changed to `--experimental-transform-types` (package.json and Dockerfile) |
| Red box "ExpoKeepAwake.deactivate rejected" | Returning to the app after switching away | Fixed in PR #55: `useKeepAwake(undefined, { suppressDeactivateWarnings: true })` |
| Eye calibration camera preview black, all three checks failing | First run of dev build `00006dd7` on the realme (22 Nov); camera indicator on, CameraX logged `Failed to get Surfaces` | React Native never measures native children, so the preview stayed 0×0 and CameraX had no Surface: no preview, no frames for the face model. `SahiFaceView` now measures and lays out the preview itself (PR #55). Verified on the phone with build `ba793815`: face found at about 10 Hz, calibration finished |
| Eye calibration preview black, all three checks failing | First run of build `00006dd7`: camera indicator on, CameraX logged `Failed to get Surfaces` | React Native never measures native children, so the preview stayed 0×0. `SahiFaceView` now measures and lays out the preview itself, plus a TextureView (PR #55). Verified with build `ba793815` |
| App shows "failed to load" after installing a new build | Metro (running in web mode) had no `react-native-ble-plx` in `node_modules` of the main checkout; I had installed it only in a temporary copy | `npm install` in the main checkout and restart Metro with `--clear`. After merges the phone can also keep an old bundle: restart Metro, force-stop the app and reload |
| Pi camera service crash-looping every 3 s after a reboot | Linger made it start at boot with no camera attached (`stream.py` exits 0 when it finds no camera, so systemd just restarts it) | `rtdms-camera` disabled. Fixed properly in #68: `stream.py` exits 1 and the unit backs off (30 s, stops after 5 failures in 10 min); deployed and checked on the Pi (backup `~/rtdms/.bak-20261122-171235`). Re-enable when the ribbon is back |
| Pi BLE service crashed on start; unpaired centrals dropped | `bless` property enums are `Flag`, not int; the Pi's wireplumber also published an encrypted BLE-MIDI service | Fixed in #58; wireplumber BLE-MIDI disabled with a user config on the Pi (outside git) |
| Ruff errors merged with #58 | My review ran `docker verify` on a stale image, which also silently skipped new tests | Fixed in #62. **Always run `docker compose -f pi/compose.yaml run --build --rm verify`** |
| Dev machine disk "full" | `/tmp` is a 3.9 GB RAM-backed tmpfs and held 1.8 GB of downloaded APKs | Old APKs deleted; keep APKs out of `/tmp` |
| WhatsApp relay logged out | After switching the relay to a service it reported `whatsapp_logged_out` (401) | Re-linked at 17:05 with `relay/deploy/relink-whatsapp.sh` (old session kept renamed). Survives restart and `kill -9`. Unknown whether the session died before the switch. A QR printed by the terminal tool did not reach the user: render a PNG instead |
| Contract fixtures said 2024 but the incident id said 2026 | Pi orchestrator's CR-1 | Fixtures corrected; two Pi tests updated |
| Result screen said "Calling 123…" before any call | SOS screen | Fixed to show the real call state |
| First WhatsApp test "failed" | Number was mistyped in the first run | Retest to the right number delivered |

## Lessons from the day

- **Never trust an orchestrator's "gates green".** MAIN re-runs every gate in a clean copy. Twice a first cold run of `jest` failed (#52, #61, #63: `controls.test.tsx` timing out at 16 s) and then passed three times; cause not found, follow-up logged.
- **Stale Docker images lie.** `--build` is required for the Pi verify, otherwise new tests are skipped.
- **Check a native view on the device early.** A black preview cost three builds; a 0×0 native child is the first thing to suspect.
- **Native change means a new APK; JS-only change loads from Metro.** The app can still show an old bundle until Metro is restarted and the app force-stopped.
- **Shared scratch folders collide.** Two orchestrators overwrote each other's briefs; each now writes under its own `/tmp/claude-1000/<name>/`.
- **Don't screenshot the user's phone to debug.** Read the app's own text (`uiautomator dump` when the app is in the foreground) or ask for a screenshot.
- **Secrets stay outside git.** The Pi sudo password lives in `~/RTDMS-coord/secrets/pi.env` (mode 0600); the pairing QR with the token is only in that folder.

### Evening of 22 Nov: phone side closed

- User tried the Bluetooth link on the realme: no-code connect, reconnect, and Bluetooth off/on all work. Finding: with Bluetooth off the app showed the raw "device powered off" error. Fix #72: the link exposes `btOff`; the Drive banner and the Settings status say "Bluetooth is off".
- Cleanup: 12 agent worktrees and about 60 merged branches removed; only `main` remains. Root-owned Docker files in worktrees are removed through an alpine container.
- New note [[MVP Readiness]]: phone side is enough for a demo; the full chain still needs camera + Bluetooth + buzzer on the Pi, a real alert session, the real test SOS, pairing mode and a car test.
- Decision D23: the phone work is parked; next focus is heart rate / HRV (`models/physiology/`).

### 23 Nov: physiology pivot

- Reviewed the HR/HRV work end to end: the model and code are sound; the fatigue claim is not supported (D24).
- P0 done on two branches, not merged: `fusion/physio-guard` (physiology no longer changes live alerts; fusion 8, Pi 207 tests pass) and `physio/no-default-log` (physiology 132 pass; 5 pre-existing ruff errors in `tools/mpddf_*.py` left alone).
- Watch on the dev machine's USB is in Garmin mode (`091e:0003`, `garmin_gps` driver), not MTP; no Connect IQ SDK, Java or MTP client here yet.
- Plan: [[Physiology New Approach]].

### Night of 23 Nov: heart-rate plan carried through (user asleep, full orchestration)

- Merged: #77 packet v2 + WatchClock + HrStream, #78 fusion EmergencyMonitor / ShadowTracker /
  BreakReminder + D28 guard, #79 contract v1.3, #80 app v1.3, #81 MPD-DF shadow score, #83 Pi
  wiring, #84 watch round-trip fix. Draft #82 watch app (not compiled).
- Deployed to the Pi (`~/rtdms-pi`, backups `.bak-20261123-*`); over-the-air test with the dev
  machine acting as the watch passed; 0.35 % of one core while streaming. Evidence table in
  [[Physiology New Approach]].
- Codex implemented the core pieces; agy did read-only cross-reviews and found **6 real defects**
  that tests had missed (wall clock passed as the monotonic clock → payload `t` near 1970;
  incident window on wall time → empty clips; whole physio report cached → ACK hidden for 1 s;
  double SOS over a pending crash SOS; HTTP `/health` missing diagnostics; incident id from
  monotonic time). Two of its claims were wrong and were not applied (connect-time clock write is
  the auth signal; `snapshot.t` is never 0).

Lessons:
- **Codex errors can hide behind unrelated stderr.** Its usage limit showed only as a Notion MCP
  auth line in stderr; the real message was in `events.jsonl` (`turn.failed`). Codex quota ran
  out at ~01:30 (resets 05:57); the orchestrator finished the Pi wiring itself.
- **agy writes headless only with `--dangerously-skip-permissions`** (not approved), so agy stays
  the read-only reviewer; its reviews paid for themselves.
- **Docker images copy only listed paths:** a runtime artifact (the shadow model) must be added to
  `pi/Dockerfile`, or tests pass locally and fail in Docker.

## 23 Nov, morning: hardware in the loop

First run with the camera, phone and watch together. All of it is merged on `main` (#82, #85–#92).

- **Pi camera does the calibration, the phone only starts it (#87–#89).** The phone-camera flow was
  the cause of the inverted eye values (open 0.06, closed 0.28): the app and the unit ran their own
  timers. The unit now publishes `calibration_step` and `calibration_left_s` (contract v1.4) and the
  app follows them; the old phone flow stays under Diagnostics only. Calibration also fixed the false
  "eyes closed" while upright.
- **Alert spam fixed with one alert policy (#90 Pi, #91 phone, contract v1.5).** Two problems were
  reported: alerts during calibration, and alerts overlapping and repeating. Real log: the face state
  flickered drowsy / none every second, and the watch alternated MAX and repeated every 0.3 s.
  Now `AlertPolicy` in `fusion/`: one alert at a time by priority, held 3 s after its cause clears,
  per-level cooldowns (beep 10 s, repeated 5 s, continuous 3 s, MAX none), a new `episode` number per
  new alert or escalation, and silence while calibrating (the SOS count is also reset there). The
  phone presents each episode **once**: sound, voice and notification, each new line stops the
  previous speech, voice repeats at most every 8 s, quiet during calibration. The watch follows the
  Pi's stable alert. "I'm OK" now restarts the unresponsive count instead of flapping.
- **Verified on hardware:** camera 30 fps in-process; Pi at 0.23 % of one core idle and 0.35 % with
  the watch streaming; phone and watch connected to the Pi at the same time; real watch HR, worn flag,
  vibration and the "I'm OK" ACK; eyes closed → MAX → SOS countdown on the phone → reset; phone call
  detected → continuous alert.
- **Still wrong:** looking down gives a false "eyes closed" (needs a head-pitch guard); the camera
  mount is poor (face found in 11 of 60 frames: mount at eye level); texting untested; watch echo
  latency p50 about 0.9 s because the echo waits behind the watch's send queue (fix on the watch:
  send the echo first); watch-to-Pi clock offset spread 0.5–2.3 s.
- **Persistent deployment (#92).** The Pi now starts the product by itself at power-on (see
  [[Pi Runtime]], "Boot and persistence"). The Pi's Wi-Fi profile for the phone hotspot is system-wide,
  autoconnects with unlimited retries.

Lessons:
- **Never open Sahi from `localhost:8081` without the USB tunnel.** It gives a blank dark screen with
  only the dev-menu button. Use the Tailscale address `100.86.213.114:8081`.
- **Metro serves stale code after branch switches:** restart with `--clear` and force-stop the app.
- **Expo Router lazy-loads screens**, so grepping the entry bundle proves nothing about a screen.
- **Wireless adb works over Tailscale** (phone `100.108.251.72`, port changes per toggle; find it with
  a port scan of 30000–46000).
- **A probe request can start a real action:** a test POST to `/calibrate` ran a calibration. Probe
  with GET, or on a copy.
- **A delegated agent that reboots the Pi mid-test loses the connection:** announce reboots on the
  board and keep one controlled reboot only.

### Evening of 23 Nov: demo prep on the real Pi

- Live demo dashboard on the Pi (:8000), face mesh on the runtime camera, full-resolution face
  crop, texting removed, eyes-open reference frozen at calibration, post-calibration grace,
  drinking averaged. Driven by four recorded sessions on the Pi. Decisions D29-D35; detail,
  evidence and the report audit in [[Demo Prep 2026-11-23]].
- Pre-release branch `demo/pre-2026-11-23` merges `pi/camera-demo-flags`, `distraction/occlusion-gate`,
  `demo/live-dashboard` and this docs branch; nothing on `main` yet.

Lessons:
- **Record before tuning.** A frame + status recorder on the Pi turned three guesses (eyes gate,
  calibration, drinking threshold) into measured causes; two of the guesses were wrong.
- **Check the Pi's own config before adding flags.** `--profile pi` would have stopped the camera:
  the Pi has no `configs/profiles/`.
- **`deploy.sh` is not Windows-safe** (Windows `find` in Git Bash): one tar over ssh, md5 check.

### 30 Nov – 2 Dec: CARLA driving simulator

- **30 Nov:** CARLA 0.9.16 installed; plan written; four user decisions (D37-D40). The user
  asked for all six phases overnight with no questions. Built on `sim/carla-sim`, which merges
  `fusion/vehicle-signal` (fusion `vehicle` input + Pi `POST /vehicle`). Local only, not pushed.
  Claude's own decisions D41-D43 are for review.
- **1 Dec:** webcam mode (D44). First real drive: a sleeping head nodded past the face model's
  pitch gate and reset the 8 s closure count, so only the drowsy alert fired; fixed with
  `ClosureHold` in the webcam bridge. After the user's screenshot, the pull-over moved to `max`
  (D45). The car stops 39 s into the run instead of ~62 s.
- **2 Dec:** Epic-quality launcher (D46); docs caught up; the results table had been committed
  cut off (a "→" crashed the report under Windows cp1252), now fixed.
- **2 Dec, the Pi arrives:** Tailscale unstuck; the crash → Pi → phone SOS path (D47); the
  driver-cam panel (D48). The Pi's camera turned out dead since 04:05 Pi time: an empty eye crop
  crashed its vision thread (D50). After the fix, the first drive against the real Pi with a PS4
  pad: a guardrail crash raised `max` on the Pi and the new dash cam (D49) saved the clip.
- **16 Dec:** D52 built overnight while the user slept and checked on the Pi: the Pi runtime and
  fusion pass `eating_drinking` on (4 files copied to `~/rtdms-pi`, backup `.bak-20261216-234734`);
  the Pi's own IR pipeline fed a recorded eat/drink clip (no one sat at the camera) raised
  "eating or drinking" and the sim kept right at 80 km/h end to end over Tailscale; the live IR
  camera reached the sim too. 12/12 runnable CARLA scenarios pass; the 60-car one crashes CARLA's
  tick on the old code as well. Nothing committed.
- Full story with every number: [[CARLA Simulator Build Record]]. Plan and options:
  [[CARLA Driving Simulation Plan]].

Lessons:
- **Test with a real person early.** The nod reset and the "looking down reads as closed"
  problem only showed up when the user actually fell asleep in front of the webcam; the scripted
  driver never nods.
- **Fixed-time test setups go stale when behaviour moves.** The traffic scenario's cars were
  timed for the old pull-over and silently stopped testing the gap check.
- **Check generated files after regenerating them.** A redirect that crashed half-way left a
  plausible-looking file that was committed.
- **Open fusion question:** eyes shut, then the face lost before 8 s gives no alarm at all.
- **A dead worker thread in a live service looks healthy to systemd.** The Pi's vision thread
  died and the service stayed `active` for hours; only `/health` (`camera: lost`) and a
  frozen fps in `/status` gave it away. Check `/health`, not just `systemctl status`.

## Open product and technical questions

See [[Open Items and Next Steps]].
