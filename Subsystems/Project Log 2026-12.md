---
title: "Project Log: Dec 2026 (decisions, evidence, lessons)"
tags:
  - log
  - decisions
  - project
aliases:
  - Decision log Dec 2026
status: current
period: 2026-12-21 to
---

# Project Log: Dec 2026

## 2026-12-21: app restart, research, SOS pivot, 1.0 plan

### Where things stood
- Nothing has changed in `app/`, `pi/`, `contracts/` or `relay/` since the 24 Nov "Final Blow" freeze (PR #98). The only work since then is physiology (PRs #101 and #102, and `physio/forecast-sim`).
- [[Open Items and Next Steps]] is stale: it says PRs #94 and #101 are open, but both are merged.
- **The app works.** It has:
  - Drive, Trips and Settings tabs, onboarding, SOS, hidden Diagnostics, and trip and incident detail screens.
  - Bluetooth first with HTTP fallback, and a Kotlin module for SMS.
  - 51 test files and no real TODO markers.
  - It still looks like a prototype.

### Bugs found (checked by hand)
- The app sends SOS `kind: "unresponsive"` (`app/src/services/sos-channels.ts:130`). The relay accepts only `crash` or `manual` (`relay/src/domain/validate.ts:36`), so it rejects that kind with `invalid_kind`.
- `contracts/pi-link/validate.py` fails on `fixtures/physio.json`. The Pi and the app both use `ack_age_s`, but the schema does not allow it.
- **Smaller mismatches:**
  - The app's `PiHealth` type lacks the `contract` field.
  - `app/docs/API.md` still says 5 Hz polling, but the contract now uses 1 Hz notify.
  - HTTP ports disagree (8080, 8090, 8081 and 8787 or 8088).
  - Incident clips have no video frames (`jpeg=None` in `pi/src/rtdms_pi/main.py`).

### Research
- **Report:** `reports/Driver safety companion apps.md`. It covers dashcam companion apps, fleet driver-monitoring apps, crash detection and SOS, insurer driving-score apps and phone drowsiness apps. Notes are in `research_notes/Driver safety companion apps/`.
- **Review data:** 14,856 Google Play and App Store reviews from 27 apps (US stores). About 7,500 rated 1–3 stars were grouped by theme. Reddit was deliberately skipped.
- **Top complaints:**
  - Connection and pairing failures: 26–41% of low-rated dashcam reviews, 62% for VIOFO.
  - Crashes: 15–23%.
  - Paywalls and forced accounts: up to 37–40%.
  - Slow clip transfer: 11–18%.
  - Unfair or opaque scores and false distraction flags.
- **Lesson:** competitors lose users through broken pairing, forced accounts, paid safety features and scores they can't explain, not through missing detectors.

### Decisions
- **No WhatsApp.** SOS is an SMS to every contact plus push notifications to contacts who have Sahi. [[WhatsApp SOS Relay]] is retired as a WhatsApp channel; `relay/` gets reused as the cloud SOS service.
- **Cloud hosting is allowed** for SOS and push. Trips, biometrics and footage stay on the device.
- **Egyptian rules** on automated emergency messages are not a planning constraint.
- **Goal:** a polished, full product app ("full-fledged, fancy"), not more documentation.

### Plan
- [[Sahi 1.0 Build Plan]] (proposed), based on [[Sahi 1.0 Astra Consult 2026-12-21]], a read-only review by Codex `gpt-6.3-astra`.
- **Open decisions:**
  - Does the main SMS path stay on the phone (Claude's recommendation) or move to a cloud provider (astra's)?
  - Is the SOS countdown 30 s or 45 s?
