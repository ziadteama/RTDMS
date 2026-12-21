---
id: SAH-20
title: "Stable SOS ID and fresh, dated location in SOS messages"
milestone: M1
zone: app
branch: app/sos-location
profile: safety
---
# SAH-20 — Stable SOS ID and fresh, dated location in SOS messages

**Why:** emergency.ts generates a new ID during dispatch and can send an arbitrarily old location fix.

**What:** One emergency ID from trigger to completion; location carries timestamp and accuracy; stale/unavailable wording.

**Done when:** Unit test: ID unchanged across retry; stale fix (>2 min) labelled in the SMS text.

**Refs:** astra §2.4-2.5; app/src/services/emergency.ts:80-119

**Branch:** `app/sos-location`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
