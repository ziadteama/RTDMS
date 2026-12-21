---
id: SAH-43
title: "Abuse controls: SMS pumping, OTP limits, consent enforcement"
milestone: M3
zone: cloud
branch: relay/abuse-controls
profile: safety
---
# SAH-43 — Abuse controls: SMS pumping, OTP limits, consent enforcement

**Why:** THR-6: cloud SOS API can be abused; relay key is in the APK today.

**What:** Per-destination/IP/device quotas, OTP cooldowns and attempt limits, enumeration-safe responses, reserved capacity for real emergencies, STOP handling.

**Done when:** Abuse test suite passes; no shared key in the APK.

**Refs:** THR-6; astra §2.2

**Branch:** `relay/abuse-controls`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
