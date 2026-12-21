---
title: "Sahi 1.0 Build Plan — a polished, full product app"
tags:
  - app
  - mobile
  - plan
  - product
aliases:
  - Sahi 1.0 plan
  - App build plan
status: proposed
created: 2026-12-21
---

# Sahi 1.0 Build Plan

Proposed on 2026-12-21. The goal is a polished, full product app rather than a documentation exercise. Inputs:
- [[Sahi 1.0 Astra Consult 2026-12-21]]: a read-only review by Codex `gpt-6.3-astra`.
- The competitor and app-store complaint research in `reports/Driver safety companion apps.md`.
- The app survey and decisions in [[Project Log 2026-12]].

The existing `app/docs/` (UX flows 1–9, lifecycle, validation D1–D12 and M1–M5) are the acceptance criteria. We write no new docs up front.

## Decisions this plan rests on (2026-12-21)
- No WhatsApp. SOS sends an SMS to every contact, plus a push notification to contacts who have Sahi installed.
- Cloud hosting is allowed for SOS and push. Trips, biometrics and footage stay on the phone and the unit.
- Egyptian rules on automated emergency messages are not a planning constraint.

## What 1.0 should feel like
- A premium instrument built into your car, with the warmth of a wellness app. Trust is what sets Sahi apart, and polish makes that trust visible.
- Five signature moments:
  - **Meeting the unit:** an illustrated unit wakes as Bluetooth finds it. You press its button, then calibrate.
  - **Starting a drive:** one haptic, and the parked screen turns into a minimal instrument.
  - **The alert.**
  - **SOS:** a countdown, then a live delivery row per contact.
  - **Trip recap:** an animated score, one positive note and one coaching tip.
- Keep three tabs: Drive, Trips and Settings. Clips live in Trips and the unit in Settings. Add a contact-only mode with an emergency inbox and no driver onboarding.

## Visual and motion
- Evolve `app/docs/DESIGN.md`. Keep the dark default, fixed severity colours and tabular numbers, and allow rich motion while parked.
- Libraries:
  - React Native Skia (new) for the dial arcs, score arcs, charts and timelines.
  - Reanimated 4 for transitions.
  - `@expo/ui` for native controls.
  - `expo-haptics`.
  - `expo-video` with event markers.
- Components: ProtectionDial, ReadinessStrip, ScoreArc, EventTimeline and DeliveryRow.
- Fonts: Manrope for headings and scores, the system font for controls and SOS.
- Commission monochrome illustrations of the real unit for setup. Defer Lottie and Rive.
- Above 10 km/h, remove all decoration, charts and preview, and keep only state, severity and emergency actions.

## Cloud and architecture
- **SOS service:** rebuild `relay/` without WhatsApp or Baileys. Stack:
  - Cloud Run and Postgres.
  - A queue for sends.
  - Direct FCM push.
  - Anonymous install auth.
  - Phone OTP for contacts who enrol.
- **Emergency records:**
  - Idempotent ids.
  - Separate SMS and push jobs.
  - Delivery and acknowledgement tracked as separate states.
  - Coordinates deleted after 24 h.
  - `contracts/sos-relay` v2 covers all three SOS kinds.
- **App:**
  - Turn `app/src/services/emergency.ts` and `sos-channels.ts` into a saved emergency state machine.
  - Add services for push, contacts, readiness, clip transfer and coaching.
  - Version scores and explain each deduction.
- **Pi:**
  - Secure pairing: a button opens a pairing window, then a QR or typed code, one owner, and revoke.
  - Wi-Fi only for video, with routing bound to the Pi network.
  - Fix `jpeg=None` in `pi/src/rtdms_pi/main.py` so clips get real frames.
  - Signed OTA updates with rollback.

## Open decisions
- **SMS path:** astra proposes cloud-provider SMS, which needs mobile data. The alternative is to keep the phone's own SMS (already built, works with no data) as the main path, with cloud push and cloud SMS second. Claude recommends the phone's own SMS.
- **SOS countdown:** the app defaults to 45 s (`app/src/state/settings.ts:68`) and so does `app/docs/ux/flow-5-sos.md`. Some notes say 30 s, so pick one and fix the notes.

## Phases
Each phase ends with an installable APK and a hardware demo.
1. **Trust foundation:**
   - Fix the `unresponsive` SOS kind, `physio.ack_age_s` and `PiHealth.contract`.
   - Secure pairing survives a restart and rejects other phones.
2. **Premium first drive:**
   - The new components, onboarding, calibration, and the Drive and health screens.
   - A screen-off drive and reconnect on the realme GT 6T.
3. **Emergency beta:**
   - The cloud service and contact mode.
   - A two-phone SOS test end to end, covering cancel, retry, offline states and the retraction message.
4. **Coaching and footage:** real clips, resumable downloads, trip recap, explained scores and disputes.
5. **Release:** OTA with rollback, data deletion, accessibility, a battery check and a driver pilot.

## Throw away
- The WhatsApp and Baileys code, the relay key shared inside the APK, in-memory delivery tracking, and dev open pairing.
- Rebuild the presentation of the current Drive and score screens, but keep their services and the score maths.

## Cheapest tests first
- A two-hour screen-off drive with heartbeat logs on the realme phone.
- A prototype of the dial and timeline, measuring frame time and battery.
- Replays of drops, impacts and sunglasses against the SOS triggers before automatic escalation is turned on.

## How we build
- Opus plans and verifies. Codex or agy implement each phase from faithful briefs on `app/`, `pi/`, `relay/` and `contracts/` branches.
- Gates: tsc, eslint, jest and expo-doctor, then the device checks.
