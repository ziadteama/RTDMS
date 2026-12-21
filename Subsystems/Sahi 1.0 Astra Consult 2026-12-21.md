---
title: "Sahi 1.0 Astra Consult — 2026-12-21"
tags:
  - app
  - mobile
  - consult
  - plan
aliases:
  - Astra consult Sahi 1.0
status: reference
created: 2026-12-21
---

# Sahi 1.0 Astra Consult (2026-12-21)

This is a verbatim answer from Codex `gpt-6.3-astra`. It ran read-only on the repo (`codex exec --sandbox read-only`) and changed no files. Claude wrote the brief: build a polished, full product app, with SOS sent as SMS plus push through our own cloud and no WhatsApp. The plan drawn from it is [[Sahi 1.0 Build Plan]]. Where Claude disagrees, that plan says so under "Open decisions".

---


## 1. Product vision

Sahi is a personal driving companion that watches for danger, gets help when needed, and helps you improve.  
It should feel like a premium instrument built into your car, with the warmth of a consumer wellness app.  
Drivers should always know whether they're protected, why something happened, and what to do next.

The research in `reports/Driver safety companion apps.md` makes the priorities clear. Across 7,498 negative reviews, connection failures, unreliable notifications and unfair scoring repeatedly undermine otherwise capable products. **Trust is the differentiator. Polish makes that trust tangible.**

### Five signature moments

| Moment | Experience |
|---|---|
| **Meeting your Sahi** | An illustrated unit wakes up as Bluetooth discovers it. Physical confirmation, a satisfying connection animation, then guided eye calibration. |
| **Starting a drive** | The parked dashboard transforms into a minimal instrument. A single haptic confirms monitoring has started. |
| **Receiving an alert** | The instrument changes severity, with one unmistakable icon, a short instruction and coordinated buzzer/watch feedback. |
| **Emergency SOS** | A commanding countdown, enormous cancellation target, then a live contact-by-contact delivery timeline. |
| **Finishing a trip** | A beautifully drawn journey timeline, animated score reveal, one positive observation and one actionable coaching tip. |

## 2. Complete v1.0 feature set

**Exists** means implemented in some form today, without implying hardware validation. **Extend** means build on existing functionality. **New** means a new product capability.

| Area | Exists | Extend | New |
|---|---|---|---|
| **Drive** | Live driver state, automatic trips, driving lock | Premium parked dashboard, protection readiness, reconnect, persistent monitoring notification | Pre-drive health summary, explicit monitoring pause, recording-gap warnings |
| **Alerts** | Drowsiness, distraction, phone use, drinking, sound, vibration, sensitivity | Per-category controls, severity-specific presentation, Garmin and buzzer coordination, alert preview | Repeat suppression, gradual first-week introduction, false-alert feedback |
| **SOS & contacts** | Crash/manual/unresponsive triggers, configurable countdown, contacts | Detection health, countdown cancellation, watch acknowledgement, contact testing, delivery history | Cloud SMS to every active contact, push to enrolled contacts, retractions, recipient acknowledgement |
| **Contact role** | — | — | Invitation acceptance, emergency inbox, driver location and timestamp, call driver, open Maps, acknowledge, opt out; no Pi required |
| **Trips & coaching** | Trip history, score, weekly trends | Trip details, event explanations, measured evidence, incident links | Rolling 14-day score, passenger reclassification, disputes, positive highlights, personalized weekly coaching |
| **Unit** | BLE discovery, reconnect, phone eye calibration, setup preview, health | Secure pairing, calibration confirmation, guided recovery, forget/re-pair | Firmware version, optional signed OTA, rollback, lost-phone ownership reset |
| **Clips** | Incident queue, timeline, video player | Real footage, reliable retrieval, download progress | Local library, resumable transfer, storage management, consent before export |
| **Account/cloud** | Secure install identity, relay registration | Authenticated installation | Optional verified phone identity, recipient enrollment, device management |
| **Settings/privacy** | Theme, permissions, emergency preferences, deletion, hidden Diagnostics | Permission recovery, understandable privacy controls | Retention choices, cloud deletion, contact consent management, data export |

**Keep the three tabs.** Drive, Trips and Settings are sufficient. Unit belongs under Settings with a prominent dashboard shortcut. Clips belong inside Trips. Contact-only users get an emergency inbox without driver onboarding. Dual-role users can access both.

## 3. Visual and motion direction

### Evolve the existing design system into a premium instrument

Keep `app/docs/DESIGN.md`'s neutral surfaces, fixed severity colors, dark default, tabular numerals and accessibility dimensions. Explicitly relax its prohibition on decorative motion **while parked**.

- **Drive:** A large circular instrument composed of fine concentric arcs, subtle graphite gradients and a central driver-state symbol. Below it, a compact readiness strip for Unit, Camera, Watch and SOS. Avoid a grid of unrelated cards.
- **Trips:** Generous typography, custom score arcs, continuous event timelines and elegantly annotated charts. Give event evidence the visual prominence of a fitness workout breakdown.
- **Setup:** Commission a consistent set of monochrome vector illustrations showing the actual unit, camera alignment, eye positions and connection steps.
- **Typography:** Introduce bundled Manrope for prominent headings and scores. Retain system text for controls, instructions and emergency screens.

### Implementation choices

| Technology | Use |
|---|---|
| Reanimated 4 | Instrument transitions, 250 ms state changes, 600–900 ms recap reveals, gesture-driven timelines |
| React Native Skia **(add)** | Instrument arcs, chart paths, gradients and event markers |
| `@expo/ui` | Native switches, pickers, sliders and date controls |
| `expo-haptics` | Pairing confirmation, calibration milestones and countdown feedback |
| `expo-video` | Incident playback synchronized with event markers |
| Rive/Lottie | Defer initially. Custom vectors and Reanimated cover most needs without another runtime. |

Build reusable `ProtectionDial`, `ReadinessStrip`, `ScoreArc`, `EventTimeline` and `DeliveryRow` components.

**Above 10 km/h**, remove ornamental motion, charts, camera preview and navigation distractions. Preserve emergency actions, large typography, meaningful severity transitions and reduced-motion support.

## 4. Architecture

### Cloud emergency service

Reuse `relay/`'s Node.js/TypeScript foundation, Docker packaging, validation and tests. Replace its transport and persistence architecture.

- **Hosting:** Google Cloud Run, managed PostgreSQL, Cloud Tasks, Secret Manager and operational monitoring.
- **SMS:** A commercial transactional SMS provider, selected after Egyptian carrier testing. Send independently to every active contact, including app users.
- **Push:** Direct FCM HTTP v1 through Firebase Admin SDK. Add `expo-notifications` for native device tokens, notification channels and response handling. [Expo's direct FCM integration](https://docs.expo.dev/push-notifications/sending-notifications-custom/) supports this approach.
- **Identity:** Anonymous authenticated installation for drivers, with phone OTP verification for recipient enrollment and optional recovery. No mandatory login for local driving, trips or footage. Add abuse controls before enabling cloud sends.
- **Data:** Installations, verified identities, contact relationships, device tokens, emergencies, delivery attempts and acknowledgements. Keep trip history, biometrics and footage local. Expire emergency coordinates within 24 hours.
- **Reliability:** Transactional outbox, idempotent emergency IDs, independent SMS/push jobs, provider callbacks, bounded retries and explicit failure states. Distinguish provider acceptance, delivery and human acknowledgement.

Replace `contracts/sos-relay/CONTRACT.md` with v2. Support all three emergency kinds. Remove WhatsApp entirely.

**Critical product decision:** Cloud SMS requires phone data. Show this dependency during setup and whenever connectivity fails. Offer an explicit offline SMS composer and emergency dialer. Never display a successful dispatch without evidence.

### Android application

Keep Expo Router, Zustand, SQLite, and the existing `PiTransport` abstraction.

Refactor `app/src/services/emergency.ts` and `sos-channels.ts` into a durable emergency state machine with persisted deadlines, cancellation, dispatch and recovery. Move time-critical background responsibilities into `app/modules/sahi-native` where necessary.

Add dedicated services for cloud authentication, notification registration, recipient emergencies, protection readiness, clip transfer and coaching.

Extend `app/src/trips/score.ts` with versioned calculations and explainable deductions. Preserve historical scores and exclude disputed or insufficiently monitored journeys from coaching.

### Pi integration

- Replace development open mode with a physical pairing window, QR or typed credential, encrypted authenticated BLE, single-owner authorization and revocation.
- Resolve the token provisioning discrepancy between `contracts/pi-link/CONTRACT.md` and `Subsystems/Open Items and Next Steps.md` before implementation.
- Keep BLE for normal operation. Use Wi-Fi only for setup video and footage transfer, routing video requests specifically through the Pi network so cloud connectivity remains available.
- Fix `pi/src/rtdms_pi/main.py`, which currently pushes `jpeg=None` into the incident ring. Reuse the camera's encoded frames and existing MP4 worker.
- Implement signed, optional firmware updates with compatibility checks and rollback. Preserve pairing and footage.

## 5. Shippable roadmap

Every phase ends with an installable Android build and a hardware demonstration. Use coordinated zone branches.

| Phase | Branches | Exit criteria |
|---|---|---|
| **1. Trust foundation** | `contracts/`, `app/`, `pi/`, `relay/` | Fix `unresponsive`, nullable `ack_age_s` and `PiHealth.contract`. Contract suites pass. Secure pairing survives restart and rejects unauthorized phones. |
| **2. Premium first drive** | `app/`, `pi/` | Finished visual components, onboarding, calibration, Drive and health screens. Successful realme screen-off drive, reconnect and driving-lock tests. |
| **3. Emergency beta** | `contracts/`, `relay/`, `app/` | Two-phone end-to-end SOS. SMS reaches every test contact, push reaches enrolled recipients. Cancellation, retries, offline states and retractions verified. |
| **4. Coaching and footage** | `app/`, `pi/`, `contracts/` | Real playable incident clips, interrupted download recovery, polished recap, explainable scores and disputes. |
| **5. Consumer release** | All four | OTA rollback demonstrated, privacy deletion verified, accessibility and battery checks passed, extended driving pilot completed. |

## 6. Top risks and cheapest experiments

| Risk | De-risk first |
|---|---|
| realme kills monitoring | Run a two-hour screen-off drive with timestamped heartbeat logging. |
| Cloud SOS fails silently | Test two carriers, airplane mode, expired tokens, duplicate requests and provider downtime. |
| False emergency escalation | Replay recorded impacts, dropped phones, sunglasses and prolonged eye closure before enabling automatic escalation publicly. |
| BLE/Wi-Fi contention | Run repeated reconnects alongside Android Auto, Garmin and clip downloads. |
| Pi encoding starves detection | Benchmark inference latency during ring capture and MP4 transcoding. |
| Premium visuals hurt performance | Prototype the dial and timeline first, then profile frame times and battery usage on the GT 6T. |

## 7. What I would discard

- **All Baileys/WhatsApp implementation**, shared APK relay credentials and in-memory emergency delivery tracking.
- **Development open pairing** and normal-user HTTP configuration.
- **The current Drive screen composition.** Rebuild its presentation while preserving monitoring services.
- **Prototype score presentation.** Keep the tested mathematics initially, but rebuild the explanation and coaching experience.
- **Superseded UX assumptions** in `app/docs/ux/flow-5-sos.md`, particularly WhatsApp and automatic emergency dialing. Retain the 45-second default and deliberate cancellation design.

Reuse the existing UX flows, lifecycle analysis and validation gates as acceptance criteria. The next investment should be working product surfaces and real-device evidence.

**My recommendation:** Build the premium Drive and pairing experience immediately alongside the reliability foundation. Sahi should feel exceptional from the first connection, long before every secondary feature is finished.

*Read-only repository review. No files changed or hardware tests executed.*