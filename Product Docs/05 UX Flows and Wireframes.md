---
title: "05 UX Flows and Wireframes"
tags: [product-docs, ux, flows, wireframes]
status: draft
owner: unassigned
created: 2026-12-21
sources: [app/docs/UX.md, app/docs/ux/, app/docs/LIFECYCLE.md, app/docs/lifecycle/, app/docs/DESIGN.md, "Subsystems/Sahi 1.0 Build Plan.md", "04 PRD - SRS.md"]
---

> **Purpose:** one index of Sahi user journeys: which detailed doc covers each, whether it is still valid after the 2026-12-21 decisions, and which screens 1.0 still needs wireframed.
> **Audience:** designers, app developers, delegated agents, testers.
> **Keep current:** when a flow doc is updated, change its Status here; when a new screen gets a wireframe, move it from §3 to §1. Requirement IDs refer to [04 PRD - SRS](04%20PRD%20-%20SRS.md).

Decisions that made older docs stale (2026-12-21): no WhatsApp; SOS = SMS + cloud push; cloud allowed for SOS/push (older docs say "zero-cloud", "no FCM"); no automatic emergency dialling assumed (OPEN, FR-SOS-7); countdown 30 s decided (manual 10 s); secure owner-only pairing replaces dev open pairing; Clips live in Trips, Unit in Settings; contact-only mode added.

## 1. Existing journey docs

Design foundations: [DESIGN.md](../app/docs/DESIGN.md) (tokens, dark default, severity colours; the Headlights theme, [[ADR-022 Headlights is the app theme]]), [UX.md](../app/docs/UX.md) (principles; "zero-cloud" and English-only statements need a cloud caveat).

| Journey | Doc | Reqs | Status after 2026-12-21 |
|---|---|---|---|
| Permissions and OEM background protection | [flow-1](../app/docs/ux/flow-1-permissions.md) | FR-SET-2 | Valid. Add notifications for contact push |
| Monitoring status (Drive) | [flow-2](../app/docs/ux/flow-2-status.md) | FR-DRV-1, 6 | Valid but to be re-presented (ProtectionDial, ReadinessStrip) |
| Wrong-alert feedback and "why" | [flow-3-4](../app/docs/ux/flow-3-4-feedback-why.md) | FR-ALT-6 | Valid; not built |
| **SOS** and two-stage escalation | [flow-5](../app/docs/ux/flow-5-sos.md) | FR-SOS-1..7 | **STALE**: names WhatsApp relay in dispatch, assumes automatic 123 dialling after a motionless stage 2, 45 s default (decided: 30 s; the code default is also 45 s until changed). Needs rewrite: SMS + push, delivery rows per contact, retraction, tap-to-call |
| Calibration warning, score, streaks | [flow-6-7](../app/docs/ux/flow-6-7-calibration-score.md) | FR-TRP-2, FR-UNT-3 | Partly stale: score needs explained deductions, rolling 14 days, disputes (§3) |
| Clip consent, state matrix, accessibility | [flow-8](../app/docs/ux/flow-8-clip-matrix-a11y.md) | FR-CLP-4, NFR-11 | Valid for consent/a11y; clip library and real footage retrieval not covered |
| Eye calibration | [flow-9](../app/docs/ux/flow-9-eye-calibration.md) | FR-UNT-3 | Valid (implemented) |
| App lifecycle overview | [LIFECYCLE.md](../app/docs/LIFECYCLE.md) | all | **STALE** in places: "zero-cloud", "never assumes GMS / no FCM" |
| Install → driving (states 1–8) | [states-setup](../app/docs/lifecycle/states-setup.md) | FR-UNT-1, FR-SET-* | Stale at pairing (State 4: dev/QR token model; needs one-owner pairing window) |
| Trip end → deletion (states 9–16) | [states-running](../app/docs/lifecycle/states-running.md) | FR-SET-3, FR-UNT-5 | Stale at State 16 (uninstall/deletion must include cloud records) |
| Hard cases (OEM kill, arming, reboot, deletion) | [hard-cases](../app/docs/lifecycle/hard-cases.md) | NFR-5, FR-SOS-3, FR-SET-7 | Valid core; §4.5.3 "Zero-Cloud Verification" and the no-push assumption in §4.1 stale (FCM now allowed; push can wake an app killed by ColorOS) |
| Open questions | [open-questions](../app/docs/lifecycle/open-questions.md) | — | Review against the closed OD-1/OD-2 decisions ([[ADR-013 SOS by SMS plus push no WhatsApp]]) |

Stale count: **5 docs** confirmed or likely stale (flow-5, LIFECYCLE, hard-cases verified by text search; states-setup and states-running judged stale from the decisions, not re-read in full — assumption, confirm), plus 2 partial (UX.md, flow-6-7).

```mermaid
flowchart LR
  A[Install] --> B[Consent] --> C[Permissions] --> D[Secure pairing] --> E[Eye calibration] --> F[Contacts] --> G[Idle]
  G --> H[Trip auto-start] --> I[Driving - lock] --> J[Alert] --> K{Crash?}
  K -- yes --> L[SOS countdown] --> M[Delivery rows] --> N[Contact acknowledges]
  I --> O[Trip end] --> P[Recap] --> Q[Trips list / clips]
  R[Contact-only install] --> S[Inbox]
```

## 2. Screen-content conventions for new screens

All new screens: use DESIGN.md tokens; plain words, no raw EAR/PERCLOS/HR; every state below must exist; **driving lock**: above 10 km/h only state, severity and emergency actions are shown (unlock <7 km/h), so parked-only screens are unreachable while moving and show "Available when parked" if opened.

## 3. New screens/flows needing wireframes

> **Status 2026-12-23:** a first full set exists on branch `app/wireframes` in `app/docs/wireframes/` (open `index.html`): 45 screens and 160 states, with every requirement listed in its `SCREENS.md`. The owner asked for a more branded, more professional and denser version; that redesign is in progress. **Not approved yet**, so M2 screens still wait. The specs below remain the source for elements and states.

### 3.1 Contact-role inbox (FR-CON-1..5)
- **Purpose:** contact sees and acts on a driver's emergency; no unit or driver onboarding.
- **Elements:** list of emergencies (newest first); detail: driver name, kind (crash/manual/unresponsive), time ago, location summary, buttons Call driver, Open Maps, "I'm on it" (acknowledge); retraction banner; opt-out in settings; invitation/OTP onboarding.
- **States:** loading skeleton; empty "No emergencies. You'll be notified here"; error with retry; offline shows cached items and "Can't acknowledge offline"; retracted state "Driver says they're OK".
- **Driving lock:** applies only if the user is also a driver driving; push still shows a full-screen notice with Call/Acknowledge.

### 3.2 Secure pairing (FR-UNT-1)
- **Purpose:** bind the unit to one owner phone.
- **Elements:** unit illustration waking; step "Press the button on the unit" (pairing window countdown); scan QR or type code; success; "Forget this unit"/revoke; "Unit belongs to another phone" explanation + lost-phone reset.
- **States:** loading (searching BLE); empty (no unit found, troubleshooting); error (wrong code, window expired, Bluetooth off, contract mismatch); offline n/a (local). 
- **Driving lock:** not reachable above 10 km/h.

### 3.3 Detection health (FR-UNT-4, FR-DRV-4)
- **Purpose:** answer "am I protected right now?" in plain words.
- **Elements:** ReadinessStrip (unit linked, camera sees you, calibration current, crash detection armed, contacts set); each item tappable to a fix; last check time. Engineering numbers stay in Diagnostics.
- **States:** loading "Checking"; empty n/a; error per item (camera blocked, sunglasses, overheating, firmware mismatch) with one recovery action; offline unit shows "Unit not connected" and protection level of phone-only features.
- **Driving lock:** collapses to one status chip on Drive.

### 3.4 Trip recap (FR-TRP-3, 2)
- **Purpose:** moment of reflection after trip end.
- **Elements:** animated score arc; one positive note; one coaching tip; event timeline; "Why this score" deductions; links to clips and Dispute.
- **States:** loading while the trip is finalised; empty/short trip "Too short to score" (floor); error "Couldn't finish this trip" with retry; offline-safe (local).
- **Driving lock:** shown only after trip end and parked.

### 3.5 Dispute / reclassify (FR-TRP-5)
- **Purpose:** keep scoring fair.
- **Elements:** event sheet with evidence (time, what was seen in words); options "I was a passenger", "This was wrong", note; confirmation of recomputed score.
- **States:** loading recompute; empty n/a; error "Couldn't save", retry; offline works (local).
- **Driving lock:** parked only.

### 3.6 Clip library (FR-CLP-2..4)
- **Purpose:** find, play, download, delete incident clips.
- **Elements:** list with thumbnail, date, kind, size, download state; player with impact marker; download progress with pause/resume; storage meter + delete; consent sheet ([flow-8](../app/docs/ux/flow-8-clip-matrix-a11y.md)) before export.
- **States:** loading; empty "No clips. Clips appear after an incident"; error (unit Wi-Fi unreachable, clip expired, storage full); offline: downloaded clips playable, remote ones show "Connect to your unit".
- **Driving lock:** unreachable while moving.

### 3.7 OTA update (FR-UNT-6)
- **Purpose:** safe, signed unit firmware updates.
- **Elements:** current version, available update + changes, "Update when parked" with power warning, progress, verify, reboot, success or "Rolled back to previous version".
- **States:** loading check; empty "Up to date"; error (download, signature, boot failure → rollback message); offline "Needs unit Wi-Fi/internet" (assumption — confirm which link carries the image).
- **Driving lock:** update blocked while the vehicle moves; unit continues to protect until reboot.

### 3.8 SOS delivery rows and retraction (replaces flow-5 dispatch part; FR-SOS-4..6)
- **Purpose:** show who was told and who answered.
- **Elements:** countdown with giant cancel; per-contact DeliveryRow (SMS state, push state, acknowledged); "I'm OK, send all clear"; call-help button.
- **States:** loading "Sending"; empty n/a; error per row with retry; offline "Queued, will send when signal returns".
- **Driving lock:** SOS is always allowed.

### 3.9 Smaller gaps
Pre-drive health summary and monitoring-gap warning (FR-DRV-4, FR-SET-7); data export/retention choices (FR-SET-4); account/OTP enrolment and device management (FR-ACC-2/3). (assumption — confirm that these need full wireframes rather than Settings rows)
