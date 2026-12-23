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
status: accepted
created: 2026-12-21
---

# Sahi 1.0 Build Plan

Proposed on 2026-12-21; decisions below accepted by the owner the same day. The goal is a polished, full product app rather than a documentation exercise. Inputs:
- [[Sahi 1.0 Astra Consult 2026-12-21]]: a read-only review by Codex `gpt-6.3-astra`.
- The competitor and app-store complaint research in `reports/Driver safety companion apps.md`.
- The app survey and decisions in [[Project Log 2026-12]].

The existing `app/docs/` (UX flows 1–9, lifecycle, validation D1–D12 and M1–M5) are the acceptance criteria. We write no new docs up front.

## Decisions this plan rests on (2026-12-21)
- No WhatsApp. SOS sends an SMS to every contact, plus a push notification to contacts who have Sahi installed.
- Cloud hosting is allowed for SOS and push. Trips, biometrics and footage stay on the phone and the unit.
- Egyptian rules on automated emergency messages are not a planning constraint.
- **SMS path (OD-1 closed):** the phone's own SMS is primary; cloud-provider SMS + push is second, with no simultaneous uncoordinated sends (dedupe per contact). Astra recommended the reverse; see [[ADR-013 SOS by SMS plus push no WhatsApp]].
- **Countdown (OD-2 closed):** crash SOS 30 s, manual SOS 10 s. The code default is 30 s since 2026-12-23.
- **Brand:** logo C "Night Road", tagline "Stay Sahi." ([[ADR-016 Brand identity logo C Night Road]]).
- **Distribution:** APK for the driver pilot, Google Play later; apply for the `SEND_SMS` emergency exception before the Play release ([[ADR-017 APK pilot then Google Play]]).
- **Cloud:** Cloud Run + Postgres, reusing `relay/` code ([[ADR-018 Cloud Run plus Postgres reusing relay]]). Push carries the alert only; name and location are fetched after sign-in ([[ADR-019 Alert-only push]]).
- **Watch "I'm OK" cancel** is disabled until an authenticated wearable identity bound to one incident exists ([[ADR-020 Watch cancel disabled until authenticated]]).
- **Heart rate** is stored on the phone by default, with a clear disclosure and a delete control ([[ADR-021 Heart rate stored on the phone by default with disclosure]]).
- **Owners:** face = Youssef Medhat, physiology = Ziad Hesham; others unassigned.
- **Dates and tracking:** phases are about 3 weeks each but run as overlapping parallel tracks. M0 Kickoff 2026-12-24, M1 Trust foundation 2027-01-11, M2 Premium first drive 2027-02-01, M3 Emergency beta 2027-02-15, M4 Coaching and footage 2027-03-01, M5 Release 1.0 2027-03-15, driver pilot to 2027-04-15, defence 2027-05-31. Tracked in Linear project [Sahi 1.0](https://linear.app/sahigp/project/sahi-10-9b42880b6117) (issues SAH-).

- **Update 2026-12-23:** the theme is Headlights ([[ADR-022 Headlights is the app theme]]), which replaces the font and palette notes below. The pilot has no paid SMS provider: invites are texted by the driver's phone, and the cloud path is push only.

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
  - Coordinates deleted within 24 h (hard maximum, queues and logs included); coordinate-free metadata kept 30 days (assumption — confirm).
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

## Decisions closed
No open decisions remain from 2026-12-21. The SMS path and countdown are closed above. Astra's cloud-primary SMS is the rejected alternative. Astra itself would flip to phone-native once Play approves `SEND_SMS`, Egyptian carrier and dual-SIM tests show better reach during data outages, and duplicate prevention passes; those conditions are release gates, and if Play refuses `SEND_SMS` the Play build falls back to cloud-primary ([[Astra review 2026-12-21]] §5). Fix `flow-5-sos.md` and the settings default to 30 s.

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
