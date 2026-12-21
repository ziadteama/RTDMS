---
title: "04 PRD - SRS (Sahi 1.0)"
tags: [product-docs, prd, srs, requirements]
status: draft
owner: unassigned
created: 2026-12-21
sources: [CLAUDE.md, "Subsystems/Sahi 1.0 Build Plan.md", "Subsystems/Sahi 1.0 Astra Consult 2026-12-21.md", app/docs/VALIDATION.md, app/docs/EVIDENCE.md, app/docs/lifecycle/hard-cases.md, app/docs/ux/flow-5-sos.md, contracts/pi-link/CONTRACT.md, contracts/sos-relay/CONTRACT.md, "Report/ (1.3, 3.1, 3.4)"]
---

> **Purpose:** the single requirements list for Sahi 1.0 (app + in-car unit + cloud SOS service). Other docs cite IDs from here.
> **Audience:** team, supervisor, delegated coding agents, testers.
> **Keep current:** change a requirement here first, then code. Update the Status and Traceability columns when evidence lands ([EVIDENCE](../app/docs/EVIDENCE.md)). Decisions of 2026-12-21 override older notes. Open decisions stay marked OPEN until the coordinator closes them.

Related: [[Sahi 1.0 Build Plan]] · [[Sahi 1.0 Astra Consult 2026-12-21]] · [05 UX Flows and Wireframes](05%20UX%20Flows%20and%20Wireframes.md)

## 1. Scope and personas

**In scope for 1.0:** Sahi Android app (Drive / Trips / Settings + contact-only mode), the in-car unit (Pi 5 + Hailo + IR camera + buzzer; optional watch), cloud SOS service (SMS + push, rebuilt `relay/`).
**Out of scope for 1.0:** iOS, Arabic/RTL, fleet admin console, GPS-based hospital dispatch by Sahi itself, cloud storage of trips/biometrics/footage, heart rate as a fatigue detector.

| Persona | Needs | 1.0 |
|---|---|---|
| **Driver** | Knows they are protected, gets timely unmistakable alerts, SOS reaches family, fair score | Primary |
| **Emergency contact** | Receives SOS (SMS, or push if app installed), sees where, acknowledges, calls the driver. No unit needed | Primary |
| **Fleet admin** | Fleet-wide views, policies | Later (not 1.0) |

**Ground rules (from decisions 2026-12-21):** no WhatsApp; SOS = SMS to every contact + push to contacts who have the app, via Sahi's cloud; trips, biometrics and footage stay on phone/unit; models emit scores, **fusion owns alert decisions**; bad input yields `UNAVAILABLE`, never a guess.

**Open decisions (OPEN):**
- **OD-1** SMS primary path: phone-native SMS (works without data; built; Claude recommends) vs cloud-provider SMS (astra; needs data). FR-SOS-4 is written to cover both.
- **OD-2** SOS countdown: 30 s (code `COUNTDOWN_S.crash=30`) vs 45 s (`flow-5-sos.md`). FR-SOS-2 states "configurable, default OPEN".

Priority = Must / Should / Could for 1.0. Status: **exists** (in code today, not implying hardware validation), **extend**, **new**. Status was checked against `app/src`, `pi/src`, `relay/src` on 2026-12-21; items marked (assumption — confirm) were not verifiable by file inspection.

## 2. Functional requirements

### 2.1 Drive (DRV)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-DRV-1 | The Drive tab shall show a live driver state (plain words, severity colour), connection state and protection readiness (unit linked, calibrated, camera OK, crash detection armed) | Must | extend (`screens/live`, `pi/`, arm-state) |
| FR-DRV-2 | A trip shall start automatically on BLE link + speed above threshold and end after a stop timeout, with no user action | Must | exists (`services/monitor.ts`, `trips/`) |
| FR-DRV-3 | Above 10 km/h the app shall show only state, severity and emergency actions (no charts, preview, decoration); unlock below 7 km/h | Must | exists (`use-driving-lock.ts`) |
| FR-DRV-4 | Parked, the app shall show a pre-drive health summary (unit, calibration, contacts, permissions, monitoring gap warnings) | Should | new |
| FR-DRV-5 | The driver shall be able to pause monitoring explicitly; the app shall show "not armed: paused" and log the gap | Should | extend (`settings.paused`) |
| FR-DRV-6 | A persistent "Monitoring this trip" notification shall remain while driving; unit-offline shall surface within ~1 s of the 3rd failed poll and recover without a tap | Must | exists/extend |

User story: *As a driver I want to glance at one calm screen and know Sahi is watching, so that I can keep my eyes on the road.*
Edge cases: no GPS fix; unit out of BLE range; phone rebooted mid-trip (hard-cases 4.3); unit and phone disagree on speed; passenger in car with no driving.
- **AC-DRV-1** Given a paired unit and a trip, When speed exceeds 10 km/h, Then only state, speed and hold-to-SOS are visible and it unlocks below 7 km/h (VALIDATION D4).
- **AC-DRV-2** Given the mock unit running, When it is stopped for >2 s, Then a banner appears within ~1 s of the 3rd failed poll and clears on reconnect without a tap (D7).
- **AC-DRV-3** Given the phone is locked during a drive, When 2 min pass, Then the "Monitoring this trip" notification is present and motion batches continue in logcat (D9).
- **AC-DRV-4** Given Drive is open with the mock unit, When polling for 60 s, Then ≤5 % janky frames and metric groups re-render 0× on unchanged values (D1, D2).

### 2.2 Alerts (ALT)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-ALT-1 | The unit shall raise buzzer patterns `none / short_beep / repeated / continuous / max` from `fusion.decide()` per frame; the app shall map every pattern, never quieter as severity rises | Must | exists (`fusion/`, `pi/`, `pi/alert.ts`) |
| FR-ALT-2 | The phone shall mirror unit alerts with notification, voice and vibration, including screen-off | Must | exists (`services/alerts.ts`) |
| FR-ALT-3 | Alert categories: drowsiness (eye closure/PERCLOS/microsleep), distraction (gaze/head pose off road), phone use (call, texting), drinking. Eating is unsupported | Must | exists (`models/face`, `models/distraction`) |
| FR-ALT-4 | Driver shall set sensitivity Low/Normal/High and toggle sound/vibration per category; no numeric thresholds in driver UI | Should | extend |
| FR-ALT-5 | Repeat suppression and a gradual first-week introduction shall limit alert fatigue | Should | new |
| FR-ALT-6 | The driver shall be able to flag an alert as wrong ("Why?" + feedback) and see the plain-language reason | Should | new (spec only: flow-3-4; no code found) |
| FR-ALT-7 | The wearable shall give wrist vibration on escalation and may acknowledge SOS (Garmin is a PoC sensor; inputs vendor-agnostic) | Could | extend (`pi/watch_alert.py`) |

User story: *As a driver I want a clear, escalating warning when I drift, and no false alarms that make me turn Sahi off.*
Edge: sunglasses/mask (face `UNAVAILABLE`, show "Can't see you", never alert on a guess); lighting; alert during SOS countdown.
- **AC-ALT-1** Given the mock scenario, When severity rises, Then output is monotone non-decreasing and every pattern is mapped (`pi/alert.test.ts`).
- **AC-ALT-2** Given the phone is locked, When an alert escalates, Then notification + voice + vibration fire (D8).
- **AC-ALT-3** Given Remove-animations is on, When a `max` alert shows, Then no pulse/scale but colour and progress remain (D3).
- **AC-ALT-4** Given eyes closed beyond the drowsiness threshold, When replayed on the unit, Then the alert reaches the buzzer in <500 ms end to end (NFR-1; TC-ALT-LAT placeholder).

### 2.3 SOS and contacts (SOS)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-SOS-1 | SOS triggers: crash (phone IMU + GPS speed drop), manual hold-to-SOS, `unresponsive` (unit emergency monitor). All use one saved emergency state machine | Must | extend (`crash/`, `services/emergency.ts`; `unresponsive` kind needs fix per Build Plan phase 1) |
| FR-SOS-2 | A full-screen countdown with a large cancel target, alarm tone, TTS and haptics from t=0; length configurable 30/45/60 s, default OPEN (OD-2) | Must | exists (30 s) |
| FR-SOS-3 | Crash detector arms only at >20 km/h with fresh GPS + motion; visible arming state; ≥4 g spike + speed drop + stillness; hard cases (drop, bump, braking) must not trigger | Must | exists (`crash/arm-state.ts`) |
| FR-SOS-4 | On expiry, SMS to **every** contact (GSM-7, ≤160 chars, coordinates + time, no URL) via the OD-1 path, plus push to contacts who have the app via the cloud; jobs idempotent, delivery and acknowledgement tracked separately | Must | extend (`sos-channels.ts`; WhatsApp channel to be removed; cloud rebuilt) |
| FR-SOS-5 | The SOS screen shall show one live delivery row per contact (queued/sent/delivered/failed/acknowledged); undelivered shall retry with backoff and persist across restart | Must | extend (`incident-queue.ts`) |
| FR-SOS-6 | Cancel after dispatch shall send a retraction message ("I'm OK") to all contacts | Should | new |
| FR-SOS-7 | Emergency escalation to calling emergency services: stage 2 is a tap-to-call prompt; automatic dialling is (assumption — confirm) dropped/OPEN since flow-5 is stale | Should | extend |
| FR-SOS-8 | Contacts: add/edit/remove (E.164, Egypt prefixes 010/011/012/015), test message, active/inactive, role (see 2.4) | Must | exists/extend (`screens/contacts.tsx`, `phone.ts`) |
| FR-SOS-9 | Cloud SOS records shall delete coordinates after 24 h; relay auth by install id, no shared key inside the APK | Must | new |
| FR-SOS-10 | SOS shall never depend on the unit: phone-only crash detection works with the unit absent or off | Must | exists |

User story: *As a driver in a crash I want family told within a minute with my location, and I want to cancel a false alarm easily.*
Edge: no mobile signal (SMS queued; OD-1); airplane mode; contact without Egypt prefix; duplicate trigger; app killed mid-countdown; phone dropped (M1); sunglasses/impact replay before automatic escalation is enabled.
- **AC-SOS-1** Given crash detection enabled, speed >20 km/h, When a 4 g+ spike is followed by stop and stillness, Then the countdown appears within ~6 s; drop, bump, braking and roller-coaster replays produce none (`detector.test.ts`, M1–M3).
- **AC-SOS-2** Given a test contact, When the countdown runs out, Then SMS and push are dispatched in parallel, a channel failure never blocks the other, each contact row updates live, and the incident logs "Help requested" (D10, `sos-channels.test.ts`).
- **AC-SOS-3** Given the countdown, When the driver taps cancel before expiry, Then nothing is sent; Given it was already sent, Then a retraction is delivered (TC-SOS-RETRACT).
- **AC-SOS-4** Given no data connection, When SOS fires, Then SMS is attempted/queued, retried after 60 s without a delivery report, and status is never "delivered" unless reported.
- **AC-SOS-5** Given the app is killed during the countdown, When it restarts, Then the saved emergency state resumes or resolves visibly (TC-SOS-RESUME).
- **AC-SOS-6** Given a worst-case coordinate/time string, Then the SMS is GSM-7 and ≤160 chars (`sos-message.test.ts`).

### 2.4 Contact role (CON)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-CON-1 | A person can install Sahi as **contact-only**: no driver onboarding, no unit, no camera permission | Must | new |
| FR-CON-2 | Contact enrolment: invitation link/code from the driver, phone OTP verification, explicit consent; opt out any time (both sides) | Must | new |
| FR-CON-3 | Emergency inbox: push on SOS, shows driver name, location, timestamp; actions call driver, open Maps, acknowledge ("I'm on it") | Must | new |
| FR-CON-4 | Acknowledgement is propagated to the driver's delivery row | Should | new |
| FR-CON-5 | A user may hold both roles (dual-role) without re-onboarding | Could | new |
| FR-CON-6 | Contacts without the app still get SMS (no loss of coverage) | Must | extend |

Edge: contact changes number; contact declines; push token expired; contact receives retraction after viewing; driver deletes account.
- **AC-CON-1** Given a driver with an enrolled contact, When SOS dispatches, Then the contact's phone shows a push with location and an Acknowledge action, and the driver's row shows "acknowledged" (two-phone test, Build Plan phase 3).
- **AC-CON-2** Given a contact opts out, When the next SOS is dispatched, Then no push is sent to them and the driver sees "opted out".
- **AC-CON-3** Given a fresh install by a contact, When onboarding completes, Then no driver permission prompts or unit pairing appear.

### 2.5 Trips, score and coaching (TRP)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-TRP-1 | Trips are stored on the phone only: start/end, route summary, events, score, linked incidents | Must | exists (`state/db.ts`, `trips/`) |
| FR-TRP-2 | A versioned safety score with each deduction explained in plain language and shown with measured evidence; short-trip floor | Must | extend (`trips/score.ts`) |
| FR-TRP-3 | Trip recap at trip end: animated score, one positive note, one coaching tip | Should | new |
| FR-TRP-4 | Rolling 14-day score, weekly trend and weekly coaching | Should | extend (weekly trend exists) |
| FR-TRP-5 | Driver can reclassify a trip as passenger and dispute an event; disputes recompute the score and are kept locally | Should | new |
| FR-TRP-6 | Trip detail timeline with events and incident/clip links | Should | extend (`app/trip/[id].tsx`) |

User story: *As a driver I want a fair, explainable score so I trust and improve with it.*
Edge: very short trip; trip with unit offline gap; score changes when scoring version changes; zero events.
- **AC-TRP-1** Given trip events, Then score is monotone in events and ≥ floor for short trips (`score.test.ts`).
- **AC-TRP-2** Given a deduction in the detail view, When tapped, Then the plain-language reason and evidence appear; no raw EAR/PERCLOS (audience check).
- **AC-TRP-3** Given a disputed event, When confirmed, Then the score is recomputed and the change is visible (TC-TRP-DISPUTE).

### 2.6 Unit: pairing, calibration, health, OTA (UNT)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-UNT-1 | Secure pairing: unit button opens a time-limited pairing window; QR or typed code; **one owner**; pairing survives restart; other phones rejected; owner can revoke/forget; no dev open pairing in release | Must | extend (token in `pi/pairing.py`; dev open mode to remove) |
| FR-UNT-2 | Transport: BLE first (alerts, status, <100 ms trigger), Wi-Fi only for video, routing bound to the Pi network so mobile data still works | Must | extend (`pi/ble`, `services/ble-link.ts`) |
| FR-UNT-3 | Guided eye/position calibration with framing check, 10 s/3 s steps, voice cues, confirmation; recalibrate any time | Must | exists (`screens/calibration`, `pi-calibration`) |
| FR-UNT-4 | Detection health: camera, models running, temperature/throttle, last frame age — shown to the driver as plain readiness; engineering numbers in Diagnostics only | Must | extend (`pi/health.py`, `app/health.tsx`) |
| FR-UNT-5 | Guided recovery for unit-offline, camera blocked, contract version mismatch, forget/re-pair | Should | extend (states-running 14,15) |
| FR-UNT-6 | Firmware version display; signed OTA with rollback; lost-phone ownership reset | Should | new |
| FR-UNT-7 | The unit shall keep working alone (buzzer alerts) without a phone | Must | exists (`pi/runtime.py`) |

Edge: phone not the owner; two units; unit shipped with stale contract; OTA power loss; thermal throttle at 50 °C.
- **AC-UNT-1** Given an owner-paired unit, When another phone attempts to connect, Then it is rejected; After restart the owner still connects (TC-UNT-PAIR).
- **AC-UNT-2** Given the unit QR, When scanned, Then the system connect prompt appears, Drive shows data and mobile data still works (D6).
- **AC-UNT-3** Given the mock unit, When calibration runs, Then 10 s/3 s steps run and the voice says "close your eyes" and "Calibrated" (D11).
- **AC-UNT-4** Given an OTA update that fails verification or boot, Then the unit rolls back to the previous version and reports it (TC-UNT-OTA).
- **AC-UNT-5** Given a unit contract mismatch, Then the app shows a guided message, not a crash (hard-cases 4.6.3).

### 2.7 Clips (CLP)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-CLP-1 | On incident the unit saves a ~25 s ring-buffer clip with real frames (fix `jpeg=None` in `pi/main.py`) | Must | extend (`pi/incidents`) |
| FR-CLP-2 | Clip appears in Trips with a timeline aligned to the impact (0 s), playable in-app | Must | extend (`app/incident/[id].tsx`) |
| FR-CLP-3 | Resumable download over unit Wi-Fi with progress; local library with storage management | Should | new |
| FR-CLP-4 | Explicit consent disclosure before any export/share (`flow-8`); no automatic upload | Must | exists (spec) / extend |
| FR-CLP-5 | Live camera preview only in setup/calibration, never while driving | Must | exists |

Edge: Wi-Fi out of range; storage full; unit overwrote the clip; download interrupted.
- **AC-CLP-1** Given a simulated crash, When complete, Then the clip appears in Trips, plays and downloads, 25 s long, aligned at impact (M5).
- **AC-CLP-2** Given an interrupted download, When resumed, Then it continues from the last byte (TC-CLP-RESUME).
- **AC-CLP-3** Given share, When tapped, Then the consent sheet shows first and nothing leaves the phone otherwise.

### 2.8 Account and cloud (ACC)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-ACC-1 | Anonymous install identity (random UUID in Keystore) authenticates cloud calls; wiped on reset | Must | exists (`secure-install-id`) |
| FR-ACC-2 | Optional phone-OTP verified identity, required to enrol as a contact | Should | new |
| FR-ACC-3 | Device management: list/revoke paired unit and contact registrations | Should | new |
| FR-ACC-4 | The cloud stores only SOS records (id, kind, coordinates, timestamps, delivery state); coordinates purged after 24 h; no trips, biometrics or footage | Must | new (`relay/` rebuild, `contracts/sos-relay` v2) |

- **AC-ACC-1** Given an SOS record older than 24 h, Then coordinates are gone from the cloud (TC-ACC-PURGE).
- **AC-ACC-2** Given a request with a missing or foreign install id, Then the relay rejects it (relay client tests: Bearer and X-Install-Id).

### 2.9 Settings and privacy (SET)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-SET-1 | Settings: theme, alerts, emergency (countdown, crash detection, contacts), unit, privacy, about | Must | exists |
| FR-SET-2 | Permission checklist with recovery and ColorOS/vendor guidance (battery, auto-launch) | Must | exists (flow-1; `permissions.ts`) |
| FR-SET-3 | Delete all data (app restarts at consent; trips, contacts gone); cloud deletion of registrations/records | Must | exists locally (D12) / new cloud |
| FR-SET-4 | Retention choices for trips/clips; data export | Should | new |
| FR-SET-5 | Hidden Diagnostics (version tap ×7) holds engineering controls; none on driver screens | Must | exists (D5) |
| FR-SET-6 | Consent and ability to disable monitoring; contact consent management | Must | extend |
| FR-SET-7 | Monitoring survives app kill / reboot where the OS allows; gap detection by heartbeat on next start | Should | new (hard-cases 4.1; no heartbeat code found) |

- **AC-SET-1** Given Settings → Privacy → Delete all data, When confirmed, Then the app restarts at consent with no trips or contacts (D12).
- **AC-SET-2** Given the app version tapped 7 times, Then Diagnostics opens; it is not reachable otherwise (D5).
- **AC-SET-3** Given a heartbeat gap >30 s, When the app next starts, Then the gap is shown and logged (TC-SET-GAP; hard-cases 4.1.2).
- **AC-SET-4** Given a build, Then the audience check passes: no engineering controls on driver screens (VALIDATION §1).

### 2.10 Detection on the unit (DET)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-DET-1 | Drowsiness: EAR, blink, PERCLOS, microsleep from one MediaPipe inference; eye calibration per driver | Must | exists (`models/face`) |
| FR-DET-2 | Distraction: gaze and head pose off road >2 s | Must | exists |
| FR-DET-3 | Phone use (call, texting) and drinking via IR-trained YOLO26n + face-mesh crop action classifier; eating unsupported | Must | exists (`models/distraction` v2 on Pi) |
| FR-DET-4 | Fusion decides the pattern; models only emit scores + quality; low quality yields `UNAVAILABLE`, not an alert | Must | exists (`fusion/`) |
| FR-DET-5 | Heart rate/HRV are vital signs + a quality gate only; the fatigue score is shadow and never alerts | Must | exists (shadow) |
| FR-DET-6 | All models run concurrently on Pi 5 + Hailo within the CPU/thermal budget (`vcgencmd get_throttled` clean) | Must | extend (bench pending) |

Fusion mapping (CLAUDE.md): none = normal; short_beep = short distraction/mild gaze; repeated (+vibration) = long eye closure/repeated drowsiness; continuous = phone/severe distraction; max = combined behavioural+physiological risk.
- **AC-DET-1** Given a frame sequence with eyes closed >2–3 s, Then pattern ≥ repeated (TC-DET-DROWSY).
- **AC-DET-2** Given sunglasses/mask or bad light, Then output is `UNAVAILABLE` and no alert fires (TC-DET-QUAL).
- **AC-DET-3** Given the labelled test set, Then accuracy ≥85 % (target 90 %) per category across lighting, age, gender, skin tone and eyewear (NFR-3).

## 3. Non-functional requirements

| ID | Category | Requirement | Verify |
|---|---|---|---|
| NFR-1 | Latency | End-to-end detection→buzzer <500 ms; Pi↔phone BLE trigger <100 ms; phone alert within 1 s | TC-LAT-1/2; HIL ([[HIL Test Campaign]]); not yet measured on hardware |
| NFR-2 | Latency (SOS) | Crash → countdown ≤~6 s; expiry → SMS handed to carrier ≤10 s; push enqueued ≤10 s (assumption — confirm) | M1, D10 |
| NFR-3 | Accuracy | ≥85–90 % per vision category (drowsiness, gaze, phone, drinking) across lighting and demographics; false alarms ≤ target set at pilot (assumption — confirm) | TC-DET-*; fairness eval |
| NFR-4 | Crash safety | 0 false countdowns across ≥30 min bumps (M2) and 10 hard stops (M3) | M2, M3 |
| NFR-5 | Reliability | Foreground service survives screen-off drive ≥2 h on realme GT 6T; reconnect without tap | 2 h heartbeat test (Build Plan); D8, D9 |
| NFR-6 | Reliability (SOS) | SOS persisted before delivery; retries survive restart; one channel failing never blocks others; no "delivered" without a report | AC-SOS-2/4/5 |
| NFR-7 | Performance | Drive 60 fps target, ≤5 % janky frames; unchanged metrics re-render 0×; above 10 km/h no decoration | D1, D2 |
| NFR-8 | Battery | Phone drain during a drive within target set after a measurement (assumption — confirm: <8 %/h); unit power low | TC-BAT |
| NFR-9 | Privacy | Video, landmarks, gaze, HR processed on the unit; trips/biometrics/footage on device only; cloud limited to SOS records (coords purged 24 h); no persistent biometric storage beyond local trips | AC-ACC-1; VALIDATION §1 network grep (update allowlist for cloud) |
| NFR-10 | Security | One-owner secure pairing, token mode 0600, rotation on revoke; install-id auth to cloud, no shared key in APK; signed OTA; HTTPS to cloud | AC-UNT-1, AC-ACC-2; [[Dev Environment and Test Devices]] |
| NFR-11 | Accessibility | Reduce-motion honoured; touch targets and contrast per DESIGN.md; severity never colour-only (icon+text); TalkBack labels; large SOS cancel | D3, flow-8 §4 |
| NFR-12 | Environment | Unit operates −10 °C to 50 °C, day and night; thermal throttle reported | TC-ENV (not yet run) |
| NFR-13 | Offline | Driving, alerts, crash detection and SMS work with no mobile data; cloud push and OTA degrade gracefully; app never blocks on the network | D7, AC-SOS-4 |
| NFR-14 | Compatibility | Android 12+ (API 31+), realme GT 6T/ColorOS primary; English only | VALIDATION §3 |
| NFR-15 | Quality gates | tsc, eslint, jest, expo-doctor, Android build pass; Pi tests in Docker | VALIDATION §1 |

## 4. Traceability

Evidence: **none** = no test or run; **unit** = automated test exists (container only); **device** = verified on a phone/Pi (only where [EVIDENCE](../app/docs/EVIDENCE.md) or a project log says so — as of EVIDENCE.md 2026-11-20 no phone/Pi checks were recorded there; later logs say parts ran on the realme phone and Pi, verify before citing).

| FR | Code path | Test reference | Evidence |
|---|---|---|---|
| FR-DRV-1 | `app/src/screens/live/`, `pi/src/rtdms_pi/health.py` | D1, D2, TC-DRV-READY | unit (parse); device TBD |
| FR-DRV-2 | `app/src/services/monitor.ts`, `app/src/trips/` | `monitor.test.ts`, TC-DRV-TRIP | unit |
| FR-DRV-3 | `app/src/screens/live/use-driving-lock.ts` | D4 | none (device) |
| FR-DRV-4/5 | `app/src/screens/settings/privacy-section.tsx` (pause) | TC-DRV-PREDRIVE | none |
| FR-DRV-6 | `app/src/services/poller*.ts` | D7, D9, `poller-ble.test.ts` | unit |
| FR-ALT-1 | `fusion/src/dms_fusion/`, `pi/src/rtdms_pi/buzzer.py`, `app/src/pi/alert.ts` | `alert.test.ts`, TC-ALT-LAT | unit; buzzer never run on Pi |
| FR-ALT-2 | `app/src/services/alerts.ts` | D8, `alerts.test.ts` | unit |
| FR-ALT-3 | `models/face`, `models/distraction` | TC-DET-* | model evals (see subsystem notes) |
| FR-ALT-4..6 | `app/src/screens/settings/alerts-section.tsx` | TC-ALT-FB | none |
| FR-ALT-7 | `pi/src/rtdms_pi/watch_alert.py` | TC-ALT-WATCH | none |
| FR-SOS-1/3 | `app/src/crash/`, `app/src/services/emergency.ts` | `detector.test.ts`, `arm-state.test.ts`, M1–M3 | unit; M-tests none |
| FR-SOS-2 | `app/src/app/sos.tsx` | D10, TC-SOS-CD | none |
| FR-SOS-4/5 | `app/src/services/sos-channels.ts`, `incident-queue.ts`, `relay/` | `sos-channels.test.ts`, `incident-queue.test.ts`, D10 | unit; WhatsApp path verified, to be replaced |
| FR-SOS-6/9 | new (`relay/`, `contracts/sos-relay`) | TC-SOS-RETRACT, TC-ACC-PURGE | none |
| FR-SOS-8 | `app/src/screens/contacts.tsx`, `services/phone.ts` | `phone.test.ts` | unit |
| FR-CON-1..5 | new (app contact mode, `relay/`) | AC-CON-1..3, TC-CON-* | none |
| FR-TRP-1/2 | `app/src/trips/score.ts`, `state/db.ts` | `score.test.ts`, `db.test.ts` | unit |
| FR-TRP-3..6 | `app/src/app/trip/[id].tsx`, `screens/trips/` | TC-TRP-* | none |
| FR-UNT-1 | `pi/src/rtdms_pi/pairing.py`, `app/src/screens/pair*.tsx` | D6, TC-UNT-PAIR | partial (token); owner-only not built |
| FR-UNT-2 | `pi/src/rtdms_pi/ble/`, `app/src/services/ble-link.ts` | `ble-link.test.ts`, bench in [[Phone-Pi Link]] | bench numbers exist (Pi Bluetooth ran) |
| FR-UNT-3 | `app/src/screens/calibration/`, `pi-calibration/` | D11, `calibration-machine.test.tsx` | unit |
| FR-UNT-4/5 | `pi/health.py`, `app/src/app/health.tsx` | TC-UNT-HEALTH | none |
| FR-UNT-6 | new | TC-UNT-OTA | none |
| FR-CLP-1..3 | `pi/src/rtdms_pi/incidents/`, `app/src/app/incident/[id].tsx` | M5, TC-CLP-* | none (Pi camera path never run) |
| FR-ACC-* | `app/src/state/secure-install-id.ts`, `app/src/services/relay/`, `relay/` | `secure-install-id.test.ts`, TC-ACC-* | unit (install id) |
| FR-SET-1..3,5 | `app/src/screens/settings/`, `services/permissions.ts`, `app/privacy.tsx` | D5, D12 | none (device) |
| FR-SET-7 | none yet | TC-SET-GAP | none |
| FR-DET-1..4 | `models/`, `fusion/`, `pi/` | model suites + [[HIL Test Campaign]] | see [[Face Subsystem]], [[Distraction Subsystem]] |
| FR-DET-5 | `models/physiology/`, `pi/garmin_source.py` | physiology Docker verify | unit/replay |
| FR-DET-6 | `pi/` | TC-DET-PERF (Pi concurrent bench) | pending |

## 5. Counts

FR: 64 (43 Must, 19 Should, 2 Could) · NFR: 15 · AC: 37. Recount if you edit.
