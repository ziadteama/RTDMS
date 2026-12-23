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

## 2026-12-23: branches merged, wireframes, durable SOS

### Merged to main
- Nine local branches (brand, product docs, competitor research, contract 1.6, safety quick fixes, cloud SOS v2, CI, Codex handoff, HR forecast simulation), then Youssef's work: Headlights (PR #103), the CARLA simulator, the vehicle signal and the crash alarm, plus the Task 6 evaluation.
- Contract: `CR-PHYSIO-ACK-AGE` is 1.6, `CR-VEHICLE-CRASH` became **1.7**.
- **Safety change made while merging:** the crash-alarm branch could dial an emergency number on its own, and older installs had "ambulance" stored. Automatic calling now reaches the first contact only, is off by default, and settings version 3 resets the old value. 123 stays tap-to-call (FR-SOS-7).

### Decisions
- **Headlights is the app theme** ([[ADR-022 Headlights is the app theme]]). Night Road stays the logo, in Headlights colours (assumption — confirm).
- **The realme GT 6T is the development phone** ([[Dev Environment and Test Devices]]).

### Wireframes
- Codex built 45 screens and 160 states from the product spec in the Headlights look (`app/docs/wireframes/`, branch `app/wireframes`). `node check.mjs` checks them against `SCREENS.md`.
- The owner found them complete but not branded or professional enough, and too large. `gpt-6.3-astra` redesigned them: smaller scale, stronger layouts, the logo, Trips as the showpiece. The owner approved that version the same day.

### Durable SOS (SAH-7)
- A native engine now owns the countdown and the SMS: saved to disk before anything else, alarms as a backup if Android kills the app, one record per contact with real sent and delivered evidence, and no automatic repeat when the result of a send is unknown.
- After more than 30 minutes of delay it asks the driver instead of sending.
- Contacts can receive the message twice when the network gives no delivery report, because one resend is allowed after 60 s.
- Checked by tests only at this point; the phone results are below.
- An earlier attempt (`3888559`, in the separate clone `~/projects/RTDMS-sos-durable`) was compared and not used: it has no alarm, no delivery reports and no reboot recovery.

### Sahi 1.0 app built (branch `app/sahi-1-0`, not on main)
- The owner approved the redesigned wireframes. Setup, Drive, SOS, Trips, Settings and the contact role were then built from them by Sonnet agents and Codex, and reviewed and merged by the coordinator.
- Last full check, with the SOS fixes: types and lint clean, 1856 app tests pass (8 skipped), 36 Kotlin tests pass, debug APK builds locally.
- About 20 screens were checked on the Huawei. The side-by-side comparison with the wireframes is not finished.

### SOS on a real phone (Huawei, Android 10)
- Real texts went out 0.8 s after the countdown ended, with location, and delivery was confirmed.
- **Location was missing at first.** The first fix arrived 2.4 s after sending. The old app waited up to 5 s; the rewrite had lost that, and it is restored.
- **A cancelled SOS kept waking the app in a loop** (146 times in about 20 s). Fixed and tested.
- The countdown now uses `setAlarmClock`, because a text left 17 s late in deep sleep. The fix is **not verified** in deep sleep: the phone would not enter it again.
- An independent Codex review found 17 problems. The SOS fixes are merged into `app/sahi-1-0` (36 Kotlin tests pass) but have not run on a phone. The unit fixes are finished on `pi/link-hardening` and wait for review. End of day: [[Handoff 2026-12-23]].

### Cloud service and Firebase
- The v2 relay was extended for consent, decline, opt-out, revoke, short invite codes and corrections. 42 tests pass on real Postgres 17.
- Firebase project created for push. A dry run with the service account was accepted; **no push has reached a phone yet**. Keys stay outside the public repo (`relay/README.md`).

### Decisions
- **No paid SMS provider for the pilot (owner).** The driver's phone texts the invite code after the driver confirms, and entering the code proves the contact's number. The separate phone code is dropped from the app. Cost of this choice: no backup SOS text if the driver's phone is destroyed or has no signal.
- **A security fix must not remove monitoring.** The first fix for a second Bluetooth device inheriting the owner's session cut the phone off whenever the Garmin was connected. It was rejected and rebuilt to recognise each device; that version passes a test against the real Bluetooth library and still needs the real Pi.
- **Drinking alerts stay off:** the camera flag mixes cups and food, and eating is not supported.
- Bluetooth and local HTTP are not encrypted. Acceptable for the demo, not for customers (SAH-59).

### Lessons
- Look for other clones of the repo, not only `git worktree list`, before starting a task: two held finished or half-finished work.
- Have the design reviewed as pictures. The checker passed while text overlapped, a trip contradicted itself, and the chosen logo was missing.
- Passing tests do not show a broken product setup. Read a fix for what it removes: the Garmin problem passed all 290 unit tests.
- Keep job briefs somewhere that survives a restart. The laptop rebooted during the work; the code survived in the worktrees, but the briefs had to be recovered from Codex's session files.

### Unit and invite branches merged (local `app/sahi-1-0`)
- Review of `pi/link-hardening` found that development open mode was broken: the app sends no auth write without a token, so the unit refused its first write. Every test passed because none joined the Bluetooth adapter to open mode. Fixed, with a test.
- Review of `app/driver-invites` found that a lost reply to "Agree" left the contact stuck: the code was used up and the driver could not send another. The same install can now accept again until the code expires.
- Pausing in the app now silences the unit too (FR-DRV-5, contract 1.9). If the phone is gone for 10 minutes after its session ends, the unit resumes its alerts by design.
- Saying "أنا مش تمام" or "I am not OK" during the SOS voice check cancelled the SOS. Any "not" word or a call for help now keeps it running.

### Egyptian Arabic alert voice (branch `app/egyptian-voice`, SAH-61)
- Owner decisions: the voice Laila; the phone line tells the driver to put the phone down; every line is a direct order, never "let's"; the danger line is calm, because the first, shouted take was scary for someone driving; no English inside the Arabic SOS line; the on-screen button stays English for now (SAH-60). See [[ADR-023 Recorded Egyptian Arabic alert voice]].
- A clip held back by a phone call would have played after the call as a stale alert. It is now dropped after 0.5 s and the English voice speaks instead.
- State: all nine clips recorded, 1925 app tests pass, the APK builds with the audio player inside. **Not heard on a phone yet.** Commits are on `app/egyptian-voice`, not merged or pushed.

### Folder clean-up
- 16 old work folders were removed (about 11 GB). Their commits are in `app/sahi-1-0`; superseded drafts from three of them are saved as patches in `~/projects/RTDMS-old-work-backup`. Work now happens in `RTDMS` (main) and `RTDMS-app-next` (app).
