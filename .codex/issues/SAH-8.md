---
id: SAH-8
title: "Show SMS delivery per contact, never fake success (C2)"
milestone: M1
zone: app
branch: app/sos-delivery
profile: safety
---
# SAH-8 — Show SMS delivery per contact, never fake success (C2)

**Why:** sos-channels.ts counts opening the SMS composer as success and marks every recipient sent when any send succeeds; emergency.ts settles after 1.5 s.

**What:** Per-recipient submission evidence and sent/delivered callbacks; explicit 'unknown' state; composer fallback never shown as delivered.

**Done when:** With one SIM failure, the UI shows that contact as failed/unknown while others show sent; no path marks 'sent' without a callback.

**Refs:** astra C2; app/src/services/sos-channels.ts:80-172, emergency.ts:140-149

**Branch:** `app/sos-delivery`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
