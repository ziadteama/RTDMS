---
title: Brand Context
tags: [brand]
status: draft
created: 2026-12-21
---

# Brand Context

↑ [[Brand]] | Next: [[Positioning]] · [[Voice and Tone]] · [[Messaging]] · [[Visual Identity Brief]]

Foundation file every other brand note reads. Mirrored at `.claude/brand-context.md`. Sources: `reports/Driver safety companion apps.md`, [[Mobile App End-User Scope]], `app/docs/DESIGN.md`, [[Sahi 1.0 Build Plan]]. Not yet validated with real drivers.

## Brand
- **Name**: Sahi (صاحي, "awake" in Egyptian Arabic). The app UI is English only; the Arabic meaning is the brand story, not UI copy.
- **Category**: Personal driver-safety / driver-awareness companion (in-car unit + Android app).
- **Description**: An in-car unit (Raspberry Pi 5, Hailo AI HAT, IR driver-facing camera, buzzer) plus the Sahi Android app and optional smartwatch vibration. It catches drowsiness, distraction, phone use and drinking; detects crashes and sends SOS; keeps trips with an explainable score and incident clips. No subscription, no mandatory account; video and biometrics stay on the device.
- **Stage**: Pre-launch prototype (AASTMT graduation project heading toward a product).
- **Website**: N/A (assumption — confirm: no domain or store listing yet).

## Audience
- **Primary Audience**: Individual drivers of personal cars in Egypt: long highway runs, night driving, Cairo–Alexandria, Sahel and Upper Egypt trips. Secondary audience: the family and friends who receive their SOS. Fleets and OEMs are a later B2B channel, not the brand's focus now.
- **Key Problem**: Fatigue and phone distraction build quietly; the driver is the last to notice. When something goes wrong, nobody knows quickly. Existing tools record the crash afterwards, or watch the driver for an employer.
- **Their Language**: Drawn from ~7,500 low-rated app reviews: "won't connect", "forced to make an account", "paywall for basic features", "false alarms", "no way to say it was wrong", "dies in the background". Local framing (assumption — confirm with interviews): "نعسان" (sleepy), "الطريق" (the road), "طمّني" (let me know you're OK).

## Positioning
- **Differentiation**: Trust. Free of fees, no account, no data sale, video and biometrics never leave your devices, an explainable score, alerts that don't nag, an SOS you can interrupt. Only product combining an in-cabin camera, a private phone-side crash flow and non-surveillance coaching.
- **Competitors**: Consumer dashcams (Nextbase, Garmin, 70mai, VIOFO); fleet DMS (Netradyne, Samsara, Motive); phone crash detection (Pixel, Apple, Life360); insurer telematics apps.
- **Market Position**: Premium in feel, mass-affordable in model (no subscription). Niche today: Egyptian personal drivers.

## Brand Personality
- **Personality Words**: Awake, Calm, Candid, Caring, Precise.
- **Tone**: Plain and warm, never chatty; serious when it matters, quietly confident otherwise; no humour during alerts or SOS.
- **Voice Admires**: Apple (restraint, clarity), Oura / Calm (wellness warmth), Garmin and aviation cockpit displays (instrument calm), Monzo (honest error messages). (assumption — confirm)

## Values & Mission
- **Core Values**: Trust over engagement. Calm under pressure. Honesty about what Sahi knows. Privacy by architecture. Care for the people waiting at home.
- **Mission**: Help every driver stay awake at the wheel, and make sure someone knows when it goes wrong, without watching them for anyone else. (working draft)

## Goals
- **Primary Goal**: Turn the graduation prototype into a pilot-ready product: reliable pairing, background survival, low false-alarm rate, then a small real-driver pilot in Egypt. (assumption — confirm)
- **Key Metrics**: Pilot drivers onboarded; pairing success rate; false-alert reports per hour; SOS delivery success; 30-day retention; accuracy against the 85–90% vision targets.

## Hard constraints for all brand work
- Severity colours are fixed meaning (see [[Visual Identity Brief]]); brand colour never signals status.
- While driving: no decoration, no emoji, no humour, no marketing.
- No claim that Sahi "prevents crashes" or "saves lives". It warns and informs; the driver stays responsible.
- Anything on accuracy or false alarms stays unclaimed until measured.
