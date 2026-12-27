---
title: "Open Items and Next Steps"
tags:
  - backlog
  - status
status: current
updated: 2026-12-23
---

# Open Items and Next Steps

↑ [[Home]] | [[Project Log 2026-11]] | [[MVP Readiness]] | [[Orchestration Playbook]]

The single list of what is **not** done. Update it when something moves.

## Sahi 1.0, now (23 Dec) — detail in [[Project Log 2026-12]]

Tasks live in Linear (project Sahi 1.0, team SAH). Sections below dated November are history where they disagree with this table: WhatsApp is retired, and PR #94, the CARLA, vehicle-signal, crash-alarm and Headlights branches are merged.

The whole app is built on `app/sahi-1-0`. **Nothing from it is on `main` yet.** Start with [[Handoff 2026-12-23]].

| Item | State |
|---|---|
| SOS hardening from the review (SAH-7, SAH-20, SAH-23) | merged into `app/sahi-1-0`; not run on a phone yet |
| Unit: owner session per Bluetooth device, sensitivity, pause (`pi/link-hardening`, SAH-17, SAH-25) | reviewed and merged into `app/sahi-1-0`; needs a real Pi check with phone and Garmin together |
| Invites sent from the driver's phone (`app/driver-invites`, SAH-42) | reviewed and merged into `app/sahi-1-0`; 60 relay tests pass, Postgres included. Not tried on a phone |
| First real push alert on the realme (SAH-41) | needs the invite branch merged; Firebase is ready |
| SOS on the phone: deep sleep, exact alarms denied, reboot, force-stop, two contacts, Android 16 | not tested |
| App pause and capabilities from contract 1.9 | built (`services/pause-sync.ts`), unit tests; needs a real unit |
| Egyptian Arabic alert voice (SAH-61, ADR-023, on `main`) | built, unit tests; try on the Huawei then the realme: delay, music, Bluetooth, screen off, during a call. Re-record on a paid plan before real users |
| Arabic and English screens, including «أنا تمام» on the SOS button (SAH-60) | later, when both languages are supported |
| Side-by-side check of every screen against the wireframes | partly done |
| Tests for the contact and settings screens (inbox, consent, invite, delete dialogs) | open |
| Real Pi check: phone, Garmin, camera and buzzer together | needs the Pi |
| Backup SOS text from the cloud (SAH-40) | parked for the pilot: no paid SMS provider |
| Host the relay (SAH-44) | needs a Google Cloud billing decision |
| Encrypt the phone-to-unit link (SAH-59) | before real customers |
| Unit over-the-air updates (SAH-51) | not supported yet |
| Drinking alerts | off: the camera flag cannot tell a cup from food |
| CI: the physiology job fails (lint, SAH-4) | open |

## Live demo (23 Nov evening) — detail in [[Demo Prep 2026-11-23]]

Handoff for the next agent: [[Handoff 2026-11-23 Demo]].

| Item | State |
|---|---|
| "Looking away" while looking ahead (iris gaze 0.183 > 0.16 with the head within limits) | measurement fields deployed; 1-minute test and fix pending |
| Hand / phone at the cheek read as drinking (66-89 %) | **mitigated on `demo/held-drinking`**: mouth `held` path + ear veto + call ear-majority (`SUPER-Papa-Johns`); retest on final mount |
| Matte **black flask** at lips: hand at mouth yes, object ~0.29 (below p=0.5) → no drinking (plastic bottle OK) | **open — solve later**; `held_food3` IR domain gap, not YOLO. Write-up: `models/distraction/docs/PI_LIVE_DRINKING_PHONE_2026-11-23.md` § Open issue. Need IR flask crops + retrain/fine-tune; do not only lower `p` |
| Camera placement: side = good drinking/phone, poor eyes; frontal close = good eyes | demo compromise 50-80 cm, 25-30 deg to the side, recalibrate |
| Pi rebooted by itself 5 times on 23 Nov (2 from moving it) | check the 27 W supply and cable before the demo |
| Merge PR #94, `distraction/occlusion-gate`, `demo/live-dashboard` (pre-release `demo/pre-2026-11-23`) | not merged |
| `RTDMS-reset` uncommitted work (`/reset`, post-calibration grace) overlaps `drowsiness.py` / `stream.py` | reconcile before merging |
| Eye-closure alert at 1.5 s vs report 2-3 s | decide code or report wording |
| App clean-ups: Diagnostics "Texting" row, "(EAR)" label, demo-mode texting phase | optional |
| `deploy.sh` fails silently from Git Bash on Windows | fix or document |

## CARLA simulator — detail in [[CARLA Driving Simulation Plan]], history in [[CARLA Simulator Build Record]]

Built 2026-11-30 overnight (all 6 phases, 12/12 headless scenarios pass). Branches
`fusion/vehicle-signal` then `sim/carla-sim`, local only.

| Item | State |
|---|---|
| Review and merge `fusion/vehicle-signal` (fusion `vehicle` input, Pi `POST /vehicle`), then `sim/carla-sim` | not pushed; Pi Docker suite not run (no Docker on the laptop) |
| Drive with a real PlayStation pad; tune deadzone / expo | first PS4 drive 2 Dec; tuning open |
| Run against the real Pi (`--pi <ip>`), camera + buzzer + watch | **camera done 2 Dec** (driver-cam panel, crash → `max`); buzzer and watch open |
| Crash SOS end to end: sim crash → Pi `emergency: "crash"` → app countdown → WhatsApp + SMS | built and unit-tested (contract 1.6); needs the new app JS on the phone and a BLE link |
| Pi vision thread can die while the service stays `active` (empty eye crop, fixed 2 Dec); make a dead thread end the process so systemd restarts it | open |
| Phone crash alarm + speakerphone call (branch `app/crash-alarm`): compile in an EAS build, install on the new Android phone, test siren in silent mode, strobe, lock screen (Android 14+ grant), voice "I'm OK" in English and Arabic, call on speaker | built and unit-tested; **Kotlin not compiled** (no local Android SDK, not logged in to EAS) |
| Volunteer sessions (protocol in `sim/README.md`), then calibrate the vehicle thresholds | open |
| Fusion gap: eyes shut, then face lost **before** the 8 s trigger → no alarm at all | fixed 23 Dec in fusion; needs a run on the Pi ([[Pi Runtime]] H10) |
| Face model: looking down (e.g. at a keyboard) reads as eyes closed; seen in webcam mode | finding; check on the Pi camera |

## Hardware work (needs the Pi, the phone or a car)

| Item | State | Notes |
|---|---|---|
| BLE pairing mode (replace open mode) | not started | The Pi currently runs in DEV open mode (no token; PR pi/ble-open-mode). Build: Pi accepts the first phone for 2 minutes after a button press or `rtdms-pair --open`, the app's "Find my Sahi unit" connects and stores a server-issued token. Acceptance criteria in [[Phone-Pi Link]] (Pairing). Open mode must not ship |
| Run the Pi runtime (`pi/`) on the real Pi | **BLE part running** (22 Nov) | `rtdms-pi-user` (BLE only, `--no-camera`, port 8090, dev open mode) runs on the Pi and advertises `RTDMS-Pi`. 207 Docker tests pass. Camera, buzzer and incident parts are not run on the Pi |
| **Bench spike**: one GATT service with the Garmin characteristic + ten phone ones, phone and watch together; Wi-Fi hotspot on `wlan0` alongside | not run | Go criteria in [[Phone-Pi Link]]. The Pi hardware agent was stopped before it started |
| Pi hotspot (`wlan0`, 5 GHz) and the in-app Wi-Fi join | not tested | Only the Tailscale route has been used so far |
| Garmin watch on the Pi alongside the phone service | not tested | Watch is available (23 Nov, on the dev machine USB in Garmin mode) |
| Crash detector on real motion (bumps, drops, braking) | replay tests only | Stillness thresholds untested |
| ColorOS background kill and the "monitoring paused" status | not tested | |
| Concurrent CPU / fps / temperature budget with all models, Bluetooth and hotspot | not measured | `.cursor/rules/pi-performance-pipeline.mdc` |
| The Pi rebooted by itself twice on 22 Nov (uptime under a minute at 22:50 and 23:05) | unexplained | No reboot history (`last` empty) and no previous-boot journal. Check power supply and the 5 V rail before any long test |
| Camera server autostart | **done (linger on, 22 Nov)**; camera ribbon detached on purpose for now | `rtdms-camera` systemd user service (PR #46) runs `~/rtdms/start_stream.sh`, restarts on crash, starts at boot. Stopped while the camera is detached. Known issue: `stream.py` exits 0 when the camera is missing, so systemd restarts it every 3 s instead of failing |
| Phone eye calibration on the real phone | **flow verified on the phone (22 Nov); sync to the Pi not yet** (needs the Pi camera server, or the BLE `calibrate` command, which the app prefers when the link is Bluetooth) | Dev build `ba793815` (PR #55): camera preview, face found at about 10 Hz, user finished the calibration. Still to check: Save → Pi `/status` shows `calibrated (phone)` (the Pi camera server is stopped while the ribbon is detached), voice/haptics, onboarding order |
| Settings dropdown fix (PR #48) on the real phone | **needs the phone** | Squeezed vertical labels came from the Compose Picker; replaced with value + sheet. Only checked by tests |

## Heart rate (Garmin) — plan in [[Physiology New Approach]]

All code merged and the Pi runtime deployed (23 Nov). What is left needs hands or hardware:

| Item | State |
|---|---|
| Watch app v2 (#82) | **built, installed and working (23 Nov)**; if you changed code to make it compile, push it |
| P1 watch checks: accelerometer with HR/RR, vibration patterns, notify subscription, hold-UP ACK, battery over 30 min | needs the user + watch |
| Real watch → Pi: `/physio` shows HR, worn, quality; `/health` `physio_diag` offset spread < 100 ms | needs the watch near the Pi |
| Phone on contract v1.3 (JS only, Metro reload): clock every 60 s, `t_src: "phone"` on Pi payloads, HR switch in Settings, Diagnostics shows quality/baseline/trend | needs the phone |
| Round-trip latency Pi → watch (target < 100 ms): needs an alert change (camera back, or a phone test alert wired to a decision) | needs camera or phone |
| Unresponsive-driver SOS end to end (eyes closed ≥ 8 s → MAX → +10/20 s → phone countdown) | needs camera + phone |
| Concurrent CPU with the camera models (physiology path measured alone: 0.35 % of one core) | needs camera |
| Enable `sync_system_clock` on the Pi (needs CAP_SYS_TIME or a sudo rule; the Pi's UTC is already right, only its time zone is HST) | optional |

## Fatigue forecasting (29 Nov) — [[HR Forecast Experiment 2026-11-29]]

| Item | State |
|---|---|
| Can HR forecast fatigue? Forecasting, detrended and sequence models on Garmin-like MPD-DF | **done, both pass rules fail** ([[HR Forecast Experiment 2026-11-29]]); branch `physio/hr-forecast` not yet pushed or PR'd |
| `emergency.py`: one HR sample can shorten the SOS wait; needs persistence and a cooldown ([[Physiology Repo Review 2026-11-29]]) | not started, `fusion/` |
| `emergency.py`: "no pulse while worn" (D24) is not implemented | not started, `fusion/` |
| One-page data-collection protocol: 20 drivers × 4–6 drives, rested and sleep-restricted sessions in the simulator, chest ECG reference, blinded onset labels plus KSS every 5 min (Codex draft in [[Fatigue Forecast v1 Plan]]) | not started; unblocks camera, readiness, personal-baseline and steering features |
| Pre-drive check-in in Sahi (hours slept, wake time) → readiness to the Pi; optional Health Connect auto-fill. Vendor-neutral: the Garmin is only a PoC sensor | not started; needs a contract CR |
| Forecast model v1: a discrete-time landmark hazard model, see [[Fatigue Forecast v1 Plan]]. HR and HRV are off-by-default switches | proposed; after the verdict |
| HR forecast audit fixes: E3 time leak, test-label thresholds, RR look-ahead (W7) | done (`c50dee2`) |
| Decide: may wrist motion become a fatigue feature (steering activity)? D24 says quality only | needs the team |
| Supervisor meeting (Dr. Emad, 30 Nov): agree on the forecast direction | **final PDF ready** (`~/Documents/…(final).pdf`) |
| Polar H10 chest strap straight to the Pi | **parked** by the user; clean-ECG HRV doesn't beat time-only anyway |
| PPG-DaLiA (CC BY 4.0): measure our RMSSD error under bursty ~50 % beat loss | optional, report material |
| Optional: NeuroKit2 test-only cross-check of RMSSD/SDNN/pNN50; Welltory RR (CC0) as test data | optional |

## Next (after the 23 Nov morning test)

| Item | State |
|---|---|
| Camera mounted at eye level, then retest with frames: normal / call / texting / looking down | needs the user |
| Head-pitch guard for the false "eyes closed" when looking down | not started |
| Watch echo latency (p50 0.9 s): send the echo ahead of the watch's queue | next watch build |
| App detection settings (sensitivity) applied on the Pi | not started |
| Eating/drinking in fusion (D28: ignored until decided) | later |
| Optional agy cross-review of the alert policy (#90, #91) | optional |
| Pi: BLE open mode off once pairing mode exists; hotspot on `wlan0` | see Hardware work |

## App

| Item | State |
|---|---|
| Bluetooth transport (A3) behind `PiTransport` | **built, merged and checked on the phone (22 Nov, user)**: connects with no code, reconnects, falls back and returns. Bluetooth off now shows "Bluetooth is off" (#72) instead of the raw "device powered off" error. Not yet checked: BLE calibration sync to the Pi, screen off beyond 2 min on a long drive, reconnect after a Pi restart (user reported reconnect fine) |
| Wi-Fi joined only during video sessions, then released (A4) | not started |
| UI polish and redrawn screens with an `impeccable` critique (A5) | not started; the Stitch project still shows the old design |
| Keep-awake guard on the Drive screen | fixed (PR #55, `suppressDeactivateWarnings`) |
| Settings has no way back to pairing once a unit is saved | **done (#70, 22 Nov)** | Row "Connect a different unit" in Settings; status row shows Bluetooth or Wi-Fi |
| Demo mode should switch off when real contacts are added | reported |
| Clip handling: resumable download, consent before sharing | not started |

## SOS and relay

| Item | State |
|---|---|
| Per-request logging in the relay (numbers masked) | not done |
| WhatsApp session logged out (401) | **fixed 22 Nov 17:05** | Re-linked with `relay/deploy/relink-whatsapp.sh`; health says `connected` and it survives restart and `kill -9`. Cause of the logout unknown; watch for it again (session expiry is a known risk) |
| Real app → relay → WhatsApp test with demo mode off | pending (user); the relay is connected again |
| Cause of the blocked link in SMS (carrier or recipient) | unconfirmed; ask the recipient to check Spam and blocked |
| Relay boot start | **done 22 Nov**: linger is on for the dev machine user, so `rtdms-relay` starts at boot. Not yet tested by an actual reboot |
| Host the relay on an always-on server instead of the dev machine | open |
| WhatsApp ban risk (unofficial library, linked spare number) | accepted by the user; session expiry needs re-linking |

## Product questions (need the team)

1. How does a driver get the **pairing QR** when the Pi has no screen? Proposal: print it on the unit label at manufacturing.
2. Who mounts the camera and sets the driving position: the driver or an installer?
3. One driver per car, or several profiles?
4. Report wording: 4.3.1.1 says nothing is transmitted over Wi-Fi or Bluetooth, but the design uses a local phone link and a cloud relay with a third party (Meta). The consent text and the report should say so honestly.
5. Fleet and OEM use needs a separate manager dashboard and consent model: out of scope here.
6. Validate the needs table with **at least 5 real drivers** (15-minute test on the wireframes).

## Housekeeping

- ~~Flaky first jest run on cold trees~~ **fixed (#70):** `testTimeout` 60 s; 700 tests pass with a cleared cache.
- ~~`stream.py` exits 0 when it finds no camera~~ **fixed (#68, deployed 22 Nov 17:12):** it exits 1; the unit uses `Restart=on-failure`, 30 s backoff, stops after 5 failures in 10 min. Checked on the Pi with the camera detached. Re-enable the service when the ribbon is back: `systemctl --user reset-failed rtdms-camera && systemctl --user enable --now rtdms-camera`.
- `ruff` reports 5 errors in `models/distraction` (`hybrid.py`, `hybrid_alerts.py`, `stream.py`) that were already on main; clean them up.
- BLE numbers that missed budget: command round trip p95 96–135 ms (< 100 ms), reconnect including a scan 2.8–6.6 s (< 5 s). Re-measure with the phone; the app connects directly to the remembered device.
- Not measured: Garmin watch with the phone service, 5 GHz hotspot next to BLE, fps with camera plus BLE, Android background behaviour.

- Fusion thresholds (`eye_closure_s`, `offroad_gaze_s`, `phone_s`, sensitivity) are stored by the Pi runtime but not applied; the face and fusion owners must read them.
- Camera frames do not yet reach the Pi's incident buffer, so a saved clip has no video yet.
- The incident HTTP server uses temporary port 8081 until merged into :8080.
