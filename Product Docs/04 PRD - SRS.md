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
> **Keep current:** change a requirement here first, then code. Update the Status and Traceability columns when evidence lands ([EVIDENCE](../app/docs/EVIDENCE.md)). Decisions of 2026-12-21 override older notes (OD-1 and OD-2 are closed; see §1).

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

**Decisions closed 2026-12-21:**
- **OD-1 closed:** the phone's own SMS is the **primary** SOS path; cloud-provider SMS + push is second (fallback and coverage); no simultaneous uncoordinated sends (dedupe per contact). Astra's cloud-primary proposal is the rejected alternative ([[ADR-013 SOS by SMS plus push no WhatsApp]]).
- **OD-2 closed:** crash SOS countdown **30 s**; manual SOS countdown stays **10 s**. The code default is still 45 s (`app/src/state/settings.ts:68`) until the issue "Set the SOS countdown to 30 seconds" lands, so the code is a known mismatch.
- Distribution: APK for the pilot, Play later ([[ADR-017 APK pilot then Google Play]]). Cloud: Cloud Run + Postgres reusing `relay/` ([[ADR-018 Cloud Run plus Postgres reusing relay]]). Push carries the alert only ([[ADR-019 Alert-only push]]). Watch cancel disabled until authenticated ([[ADR-020 Watch cancel disabled until authenticated]]). Heart rate stored on the phone by default ([[ADR-021 Heart rate stored on the phone by default with disclosure]]).

Priority = Must / Should / Could for 1.0. Status: **exists** (in code today, not implying hardware validation), **extend**, **new**. Status was checked against `app/src`, `pi/src`, `relay/src` on 2026-12-21; items marked (assumption — confirm) were not verifiable by file inspection.

## 2. Functional requirements

### 2.1 Drive (DRV)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-DRV-1 | The Drive tab shall show a live driver state (plain words, severity colour), connection state and protection readiness (unit linked, calibrated, camera OK, crash detection armed) | Must | extend (`screens/live`, `pi/`, arm-state) |
| FR-DRV-2 | A trip shall start automatically when the unit connects and end after the unit has been disconnected for a timeout, with no user action (not speed-triggered) | Must | exists (`app/src/services/trips.ts:53-74`; the unit-connection trigger is built, speed is not a trip trigger) |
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
| FR-ALT-2 | The phone shall mirror unit alerts with notification, voice (recorded Egyptian Arabic, English fallback; ADR-023) and vibration, including screen-off | Must | exists (`services/alerts.ts`, `services/voice-clips.ts`); recorded voice not yet tried on a phone |
| FR-ALT-3 | Alert categories: drowsiness (eye closure/PERCLOS/microsleep), distraction (gaze/head pose off road), phone use (call, texting), drinking. Eating is unsupported | Must | exists (`models/face`, `models/distraction`) |
| FR-ALT-4 | Driver shall set sensitivity Low/Normal/High and toggle sound/vibration per category; no numeric thresholds in driver UI | Should | extend |
| FR-ALT-5 | Repeat suppression and a gradual first-week introduction shall limit alert fatigue | Should | new |
| FR-ALT-6 | The driver shall be able to flag an alert as wrong ("Why?" + feedback) and see the plain-language reason | Should | app built (`screens/trips/alert.tsx`); not tried on a phone |
| FR-ALT-7 | The wearable shall give wrist vibration on escalation. Watch "I'm OK" cancellation of an SOS is **disabled** until an authenticated wearable identity bound to one incident exists (ADR-020). Garmin is a PoC sensor; inputs vendor-agnostic | Could | extend (`pi/watch_alert.py`; cancel removal pending) |

User story: *As a driver I want a clear, escalating warning when I drift, and no false alarms that make me turn Sahi off.*
Edge: sunglasses/mask (face `UNAVAILABLE`, show "Can't see you", never alert on a guess); lighting; alert during SOS countdown.
- **AC-ALT-1** Given the mock scenario, When severity rises, Then output is monotone non-decreasing and every pattern is mapped (`pi/alert.test.ts`).
- **AC-ALT-2** Given the phone is locked, When an alert escalates, Then notification + voice + vibration fire (D8).
- **AC-ALT-3** Given Remove-animations is on, When a `max` alert shows, Then no pulse/scale but colour and progress remain (D3).
- **AC-ALT-4** Given eyes closed beyond the drowsiness threshold, When replayed on the unit, Then the alert reaches the buzzer in <500 ms end to end (NFR-1; TC-ALT-LAT placeholder).

### 2.3 SOS and contacts (SOS)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-SOS-1 | SOS triggers: crash (phone IMU + GPS speed drop), manual hold-to-SOS, `unresponsive` (unit emergency monitor). All use one saved emergency state machine | Must | SAH-7 native journal in `SosEngine.kt`, device recovery pending |
| FR-SOS-2 | A full-screen countdown with a large cancel target, alarm tone, TTS and haptics from t=0; crash countdown default **30 s**, configurable 30/45/60 s; manual SOS countdown 10 s | Must | SAH-7 native deadline, C1 screen, manual 10 s, crash and unresponsive 30 s (30/45/60); device check open |
| FR-SOS-3 | Crash detector arms only at >20 km/h with fresh GPS + motion; visible arming state; ≥4 g spike (code accepts exactly 4 g, `detector.ts:137`) + speed drop + stillness; hard cases (drop, bump, braking) must not trigger | Must | exists (`crash/arm-state.ts`, `detector.ts`; replays in `detector.test.ts`) |
| FR-SOS-4 | On expiry, SMS to **every** contact (GSM-7, ≤160 chars, coordinates + time, no URL) via the **phone's own SMS (primary)**, with cloud-provider SMS second and push to contacts who have the app via the cloud, deduplicated per contact so no contact gets uncoordinated sends from both paths; jobs idempotent, delivery and acknowledgement tracked separately (opening an SMS composer is never "sent" or "delivered") | Must | SAH-7 phone path in `SosAndroid.kt`; v2 cloud path in `sos-cloud.ts`, only while the app runs and when a service URL is built in; live service unverified |
| FR-SOS-5 | The SOS screen shall show one live delivery row per contact (queued/sent/delivered/failed/acknowledged); undelivered shall retry with backoff and persist across restart | Must | C2 rows per channel, retry, acknowledgement from the cloud; carrier and live-service checks open |
| FR-SOS-6 | Cancel after dispatch shall send a retraction message ("I'm OK") to all contacts | Should | phone all clear in `SosEngine.kt`, cloud `/retract`; device check open |
| FR-SOS-7 | Emergency escalation to calling emergency services: stage 2 is a tap-to-call prompt; automatic dialling is (assumption — confirm) dropped/OPEN since flow-5 is stale | Should | tap-to-call 123 (C4), opens the dialler only |
| FR-SOS-8 | Contacts: add/edit/remove (E.164, Egypt prefixes 010/011/012/015), test message, active/inactive, role (see 2.4) | Must | exists/extend (`screens/contacts.tsx`, `phone.ts`) |
| FR-SOS-9 | Cloud SOS coordinates shall be deleted within a **24 h hard maximum**, including queues and logs (assumption — confirm); relay auth by install id, no shared key inside the APK | Must | app side: per-install secret, shared key removed, job location dropped once posted; server retention in `relay/` |
| FR-SOS-10 | SOS shall never depend on the unit: phone-only crash detection works with the unit absent or off | Must | exists |

User story: *As a driver in a crash I want family told within a minute with my location, and I want to cancel a false alarm easily.*
Edge: no mobile signal (SMS queued); airplane mode; contact without Egypt prefix; duplicate trigger; app killed mid-countdown; phone dropped (M1); sunglasses/impact replay before automatic escalation is enabled.
- **AC-SOS-1** Given crash detection enabled, speed >20 km/h, When a 4 g+ spike is followed by stop and stillness, Then the countdown begins within 9 s of impact (NFR-2); drop, bump, braking and roller-coaster replays produce none (`detector.test.ts`, M1–M3).
- **AC-SOS-2** Given a test contact, When the countdown runs out, Then phone SMS is sent first, the cloud SMS and push path is coordinated so no contact is sent twice, a channel failure never blocks the other, each contact row updates live, and the incident logs "Help requested" (D10, `SosEngineTest.kt`).
- **AC-SOS-3** Given the countdown, When the driver taps cancel before expiry, Then nothing is sent; Given it was already sent, Then a retraction is delivered (TC-SOS-RETRACT).
- **AC-SOS-4** Given no data connection, When SOS fires, Then SMS is attempted/queued, retried after 60 s without a delivery report, and status is never "delivered" unless reported.
- **AC-SOS-5** Kill the process at five countdown offsets. Recovery preserves the original deadline and UUID, produces zero duplicate submissions and never dispatches a cancelled incident (TC-SOS-RESUME; astra review §4).
- **AC-SOS-6** Given a worst-case coordinate/time string, Then the SMS is GSM-7 and ≤160 chars (`sos-message.test.ts`).

### 2.4 Contact role (CON)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-CON-1 | A person can install Sahi as **contact-only**: no driver onboarding, no unit, no camera permission | Must | app built (role at A1, no driver permissions); not tried on a phone |
| FR-CON-2 | Contact enrolment: the driver's phone texts an invite code from its own SIM (after the driver sees it and confirms), explicit consent; entering the code proves the number, no separate OTP (owner, 2026-12-23); opt out any time (both sides) | Must | app and service built (send, code, consent, decline, app opt out); invitation links are not built; unit and service tests only, no real phone yet |
| FR-CON-3 | Emergency inbox: push on SOS carries the alert only; driver name, location and timestamp are fetched after the contact signs in (ADR-019); actions call driver, open Maps, acknowledge ("I'm on it") | Must | app built (inbox, detail, push registration); no push sender or Firebase config yet, the service sends no driver phone, and no inbox while the phone is moving in driver mode |
| FR-CON-4 | Acknowledgement (a person acting) is propagated to the driver's delivery row as a state separate from delivery (`openapi` `delivery_attempts` vs `acknowledgements`) | Should | driver row in C2, live service unverified |
| FR-CON-5 | A user may hold both roles (dual-role) without re-onboarding | Could | app built; unit tests |
| FR-CON-6 | Contacts without the app still get SMS (no loss of coverage) | Must | phone SMS to every contact; cloud SMS when that fails or is unconfirmed |

Edge: contact changes number; contact declines; push token expired; contact receives retraction after viewing; driver deletes account.
- **AC-CON-1** Given a driver with an enrolled contact, When SOS dispatches, Then the contact's phone shows an alert-only push and, after sign-in, the location and an Acknowledge action, and the driver's row shows "acknowledged" (two-phone test, Build Plan phase 3).
- **AC-CON-2** Given a contact opts out, When the next SOS is dispatched, Then no push is sent to them and the driver sees "opted out".
- **AC-CON-3** Given a fresh install by a contact, When onboarding completes, Then no driver permission prompts or unit pairing appear.

### 2.5 Trips, score and coaching (TRP)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-TRP-1 | Trips are stored on the phone only: start/end, route summary, events, score, linked incidents | Must | exists (`state/db.ts`, `trips/`); route summary not built |
| FR-TRP-2 | A versioned safety score with each deduction explained in plain language and shown with measured evidence; short-trip floor | Must | app built, version 2 (`app/docs/SCORING.md`); unit tests |
| FR-TRP-3 | Trip recap at trip end: animated score, one positive note, one coaching tip | Should | app built; score ring is not animated; unit tests |
| FR-TRP-4 | Rolling 14-day score, weekly trend and weekly coaching | Should | app built; unit tests |
| FR-TRP-5 | Driver can reclassify a trip as passenger and dispute an event; disputes recompute the score and are kept locally | Should | app built; unit tests |
| FR-TRP-6 | Trip detail timeline with events and incident/clip links | Should | app built (replay, gaps, clip links); not tried on a phone |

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
| FR-UNT-5 | Guided recovery for unit-offline, camera blocked, contract version mismatch, forget/re-pair | Should | app built for offline, forget, pair again and reset steps; not tried against a unit |
| FR-UNT-6 | Firmware version display; signed OTA with rollback; lost-phone ownership reset | Should | version display and reset steps in the app; OTA not built (no `ota` capability in the contracts, update flow is demo only) |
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
| FR-CLP-2 | Clip appears in Trips with a timeline aligned to the impact (0 s), playable in-app | Must | app built (player with 0 s marker); the unit records no video yet |
| FR-CLP-3 | Resumable download over unit Wi-Fi with progress; local library with storage management | Should | app built (resume, storage limit, delete); not tried against a unit |
| FR-CLP-4 | Explicit consent disclosure before any export/share (`flow-8`); no automatic upload | Must | app built (consent before every share) |
| FR-CLP-5 | Live camera preview only in setup/calibration, never while driving | Must | exists |

Edge: Wi-Fi out of range; storage full; unit overwrote the clip; download interrupted.
- **AC-CLP-1** Given a simulated crash, When complete, Then the clip appears in Trips, plays and downloads, 25 s long, aligned at impact (M5).
- **AC-CLP-2** Given an interrupted download, When resumed, Then it continues from the last byte (TC-CLP-RESUME).
- **AC-CLP-3** Given share, When tapped, Then the consent sheet shows first and nothing leaves the phone otherwise.

### 2.8 Account and cloud (ACC)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-ACC-1 | Anonymous install identity (random UUID in Keystore) plus a per-install secret authenticates cloud calls; revocable and rotatable; one install cannot read another's data; wiped on reset | Must | app registers and authenticates per install (`services/relay/session.ts`, driver and contact installs separate); rotation pending |
| FR-ACC-2 | Verified contact identity, required to enrol as a contact: the invite code texted to the contact's number (owner, 2026-12-23). Phone OTP is not used in the pilot (no SMS provider); the service keeps the endpoints for later | Should | app and service built; not tried against a live service |
| FR-ACC-3 | Device management: list/revoke paired unit and contact registrations | Should | app built (forget unit, remove a contact's app access by re-sending the list without them; the service has no revoke) |
| FR-ACC-4 | The cloud stores only SOS records (id, kind, coordinates, timestamps, delivery state); coordinates deleted within 24 h hard maximum including queues and logs; coordinate-free emergency metadata kept 30 days (assumption — confirm); no trips, biometrics or footage | Must | new (`relay/` rebuild, `contracts/sos-relay` v2) |

- **AC-ACC-1** At creation +24 hours, coordinates are inaccessible through every API and absent from live databases, queues and application logs. Verify using seeded records and an automated expiry audit (TC-ACC-PURGE).
- **AC-ACC-2** Given a request with a missing or foreign install id, Then the relay rejects it (relay client tests: Bearer and X-Install-Id).

### 2.9 Settings and privacy (SET)

| ID | Requirement | Pri | Status |
|---|---|---|---|
| FR-SET-1 | Settings: theme, alerts, emergency (countdown, crash detection, contacts), unit, privacy, about | Must | exists |
| FR-SET-2 | Permission checklist with recovery and ColorOS/vendor guidance (battery, auto-launch) | Must | exists (flow-1; `permissions.ts`) |
| FR-SET-3 | Delete all data (app restarts at consent; trips, contacts gone); cloud deletion of registrations/records | Must | app built: phone data, unit ownership when reachable, cloud installs with retry (unit tests) |
| FR-SET-4 | Retention choices for trips/clips; data export | Should | app built (retention, export, delete drives and heart rate); unit tests |
| FR-SET-5 | Hidden Diagnostics (version tap ×7) holds engineering controls; none on driver screens | Must | exists (D5) |
| FR-SET-6 | Consent and ability to disable monitoring; contact consent management | Must | app built (pause, contact consent); contact consent is not stored on the service beyond the accepted invitation |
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
| NFR-2 | Latency (SOS) | Across 100 qualifying crash replays, the countdown begins within 9 s of impact. With connectivity, provider submission and push enqueue each complete within 10 s of expiry at p99 (proposed release threshold, subject to pilot validation) | M1, D10; crash replays |
| NFR-3 | Accuracy | On a frozen subject-disjoint dataset, report per-category precision, recall and subgroup sample sizes. Require ≥85 % recall and precision per category (drowsiness, gaze, phone, drinking), with ≤0.2 false alerts per driving hour in pilot testing (proposed release threshold, subject to pilot validation) | TC-DET-*; fairness eval; pilot |
| NFR-4 | Crash safety | 0 false countdowns across ≥30 min bumps (M2) and 10 hard stops (M3) | M2, M3 |
| NFR-5 | Reliability | Complete three two-hour locked-screen drives per supported Android version and test OEM, with zero silent monitoring gaps exceeding 10 s and automatic reconnect within 15 s of restored availability (proposed release threshold, subject to pilot validation) | 2 h heartbeat test (Build Plan); D8, D9 |
| NFR-6 | Reliability (SOS) | SOS persisted before delivery; retries survive restart; one channel failing never blocks others; no "delivered" without a report | AC-SOS-2/4/5 |
| NFR-7 | Performance | Drive 60 fps target, ≤5 % janky frames; unchanged metrics re-render 0×; above 10 km/h no decoration | D1, D2 |
| NFR-8 | Battery | Phone drain during a drive within target set after a measurement (assumption — confirm: <8 %/h); unit power low | TC-BAT |
| NFR-9 | Privacy | Video, landmarks, gaze, HR processed on the unit; trips, heart rate and footage on device only; **heart rate is stored on the phone by default** (ADR-021) with a disclosure and a delete control; the Pi stores none; cloud limited to SOS records (coordinates deleted within 24 h); push carries the alert only | AC-ACC-1; VALIDATION §1 network grep (update allowlist for cloud) |
| NFR-10 | Security | One-owner secure pairing, token mode 0600, rotation on revoke; install-id auth to cloud, no shared key in APK; signed OTA; HTTPS to cloud | AC-UNT-1, AC-ACC-2; [[Dev Environment and Test Devices]] |
| NFR-11 | Accessibility | Reduce-motion honoured; touch targets and contrast per DESIGN.md; severity never colour-only (icon+text); TalkBack labels; large SOS cancel | D3, flow-8 §4 |
| NFR-12 | Environment | Unit operates −10 °C to 50 °C, day and night; thermal throttle reported | TC-ENV (not yet run) |
| NFR-13 | Offline | Driving, alerts, crash detection and the phone's own SMS (primary path) work with no mobile data; cloud push and OTA degrade gracefully; app never blocks on the network | D7, AC-SOS-4 |
| NFR-14 | Compatibility | Android 12+ (API 31+), realme GT 6T/ColorOS primary; English screens, Egyptian Arabic alert voice (ADR-023) | VALIDATION §3 |
| NFR-15 | Quality gates | tsc, eslint, jest, expo-doctor, Android build pass; Pi tests in Docker | VALIDATION §1 |

## 4. Traceability

Evidence: **none** = no test or run; **unit** = automated test exists (container only); **device** = verified on a phone/Pi (only where [EVIDENCE](../app/docs/EVIDENCE.md) or a project log says so — as of EVIDENCE.md 2026-11-20 no phone/Pi checks were recorded there; later logs say parts ran on the realme phone and Pi, verify before citing).

| FR | Code path | Test reference | Evidence |
|---|---|---|---|
| FR-DRV-1 | `app/src/screens/drive/`, `app/src/services/monitor-view.ts`, `pi/src/rtdms_pi/health.py` | D1, D2, TC-DRV-READY | `monitor-view.test.ts`, `drive.test.tsx`; device TBD |
| FR-DRV-2 | `app/src/services/monitor.ts`, `app/src/trips/` | `monitor.test.ts`, TC-DRV-TRIP | unit |
| FR-DRV-3 | `app/src/screens/drive/use-driving-lock.ts` | D4 | `use-driving-lock.test.ts`; device TBD |
| FR-DRV-4/5 | `app/src/screens/drive/health*`, `app/src/services/monitor-status.ts` | TC-DRV-PREDRIVE | `health-problems.test.ts`, `monitor-status.test.ts`; device TBD |
| FR-DRV-6 | `app/src/services/poller*.ts`, `monitor-status.ts`, `sahi-native/Monitoring.kt` | D7, D9 | `poller-offline.test.ts`, `monitor-status.test.ts`; screen-off device TBD |
| FR-ALT-1 | `fusion/src/dms_fusion/`, `pi/src/rtdms_pi/buzzer.py`, `app/src/pi/alert.ts` | `alert.test.ts`, TC-ALT-LAT | unit; buzzer never run on Pi |
| FR-ALT-2 | `app/src/services/alerts.ts`, `voice-clips.ts` | D8, `alerts.test.ts`, `voice-clips.test.ts` | unit |
| FR-ALT-3 | `models/face`, `models/distraction` | TC-DET-* | model evals (see subsystem notes) |
| FR-ALT-4..6 | `app/src/screens/settings/alerts.tsx`, `app/src/services/alert-policy.ts`, `alerts-sync.ts` | TC-ALT-FB | `alert-policy.test.ts`, `alerts-sync.test.ts` (FR-ALT-6 not here; fusion does not apply sensitivity yet) |
| FR-ALT-7 | `pi/src/rtdms_pi/watch_alert.py`, `app/src/services/watch-ack-cancel.ts` | TC-ALT-WATCH | none; **defect C3** (`watch-ack-cancel.ts:15–29` cancels every pending incident on any ACK; Garmin writes bypass phone auth, `phone_service.py:63–67,98–103,131–134`, `garmin_source.py:69–70`) — watch cancel to be disabled per ADR-020 |
| FR-SOS-1/3 | `app/src/crash/`, `app/src/services/emergency.ts` | `detector.test.ts`, `arm-state.test.ts`, M1–M3 | unit and streaming replays within 9 s of impact (assumes GPS fixes arrive within 1 s); M-tests none |
| FR-SOS-2 | `SosEngine.kt`, `SosAndroid.kt`, `app/src/app/sos.tsx` | `SosEngineTest.fiveKills`, `race`, TC-SOS-RESUME, D10 | SAH-7 JVM tests passed, C1 device gate open |
| FR-SOS-4/5 | `SosEngine.kt`, `SosResult`, `sos-controller.ts` | `multipartEvidenceAndRetry`, `interruptedSubmission`, `sos-controller.test.ts`, D10 | SAH-7 JVM and composer tests passed, C2 carrier and process-death checks open, cloud client `sos-cloud.test.ts`, live service open |
| FR-SOS-6/9 | `SosEngine.kt`, `sos-cloud.ts`, `relay/` | `allClearOnlyToThoseReachedOrUnknown`, `sos-cloud.test.ts`, TC-SOS-RETRACT, TC-ACC-PURGE | unit; device and server checks open |
| FR-SOS-8 | `app/src/screens/setup/` (first run, test message), `app/src/screens/settings/contacts.tsx`, `services/phone.ts`, `modules/sahi-native` `TestSms.kt` | `setup.test.tsx`, `phone.test.ts` | unit; test SMS not compiled or sent on a phone |
| FR-CON-1..5 | `app/src/screens/contact/`, `services/contact-role.ts`, `services/push.ts`, `relay/` | AC-CON-1..3, TC-CON-* | `contact-role.test.ts`, `contact.test.tsx`, `push.test.ts` |
| FR-TRP-1/2 | `app/src/trips/score.ts`, `services/trips.ts`, `state/db.ts` | `score.test.ts`, `trips.test.ts`, `db.test.ts` | unit |
| FR-TRP-3..6 | `app/src/screens/trips/`, `services/trips.ts` | `trips.test.tsx`, TC-TRP-* | unit |
| FR-UNT-1 | `pi/src/rtdms_pi/pairing.py`, `app/src/pi/pairing.ts`, `app/src/screens/setup/pair.tsx` | D6, TC-UNT-PAIR, `pairing.test.ts`, `setup.test.tsx` | app side against a simulated 1.8 unit; no real unit yet |
| FR-UNT-2 | `pi/src/rtdms_pi/ble/`, `app/src/services/ble-link.ts` | `ble-link.test.ts`, bench in [[Phone-Pi Link]] | bench numbers exist (Pi Bluetooth ran) |
| FR-UNT-3 | `app/src/screens/setup/pi-calibration/` | D11, `calibration.test.tsx` | unit |
| FR-UNT-4/5 | `pi/health.py`, `app/src/screens/drive/health*` | TC-UNT-HEALTH | `health-problems.test.ts`; device TBD |
| FR-UNT-6 | `app/src/screens/settings/update.tsx` | TC-UNT-OTA | `settings.test.tsx` (no-OTA view) |
| FR-CLP-1..3 | `pi/src/rtdms_pi/incidents/`, `app/src/services/clips.ts`, `screens/trips/` | `clips.test.ts`, M5, TC-CLP-* | app: unit; Pi camera path never run |
| FR-ACC-* | `app/src/services/relay/`, `screens/settings/devices.tsx`, `relay/` | TC-ACC-* | `contact.test.ts` (revoke) |
| FR-SET-1..3,5 | `app/src/screens/settings/`, `services/permissions.ts`, `app/privacy.tsx` | D5, D12 | `settings.test.tsx`, `privacy.test.ts`; device TBD |
| FR-SET-7 | `app/src/services/monitor-status.ts`, `sahi-native/Monitoring.kt` | TC-SET-GAP | `monitor-status.test.ts`; device TBD (no restart after reboot) |
| FR-DET-1..4 | `models/`, `fusion/`, `pi/` | model suites + [[HIL Test Campaign]] | see [[Face Subsystem]], [[Distraction Subsystem]] |
| FR-DET-5 | `models/physiology/`, `pi/garmin_source.py` | physiology Docker verify | unit/replay |
| FR-DET-6 | `pi/` | TC-DET-PERF (Pi concurrent bench) | pending |

## 5. Counts

FR: 64 (43 Must, 19 Should, 2 Could) · NFR: 15 · AC: 37 (unchanged by the 2026-12-21 rewrite; counts not re-verified). Recount if you edit.

**Known safety defects (astra review 2026-12-21, [[Astra review 2026-12-21]]):** C1 native countdown recovery and C2 carrier evidence await device validation after SAH-7. C3 watch acknowledgement can suppress unrelated emergencies; C4 crash timing contradicts the countdown requirement. They block release and are tracked in the Evidence column above.
