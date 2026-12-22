---
id: SAH-9
title: "Turn off the watch \"I'm OK\" cancel (C3, ADR-020)"
milestone: M1
zone: app
branch: app/watch-cancel-off
profile: dev
---
# SAH-9 — Turn off the watch "I'm OK" cancel (C3, ADR-020)

**Why:** One unauthenticated watch acknowledgement cancels every pending incident.

**What:** Disable watch-ack-cancel in the app; Pi ignores Garmin ACK for cancellation. Later re-enable only with authenticated wearable identity bound to one incident.

**Done when:** A watch ACK during a countdown does not cancel it; test covers it.

**Refs:** astra C3; app/src/services/watch-ack-cancel.ts; pi/src/rtdms_pi/ble/phone_service.py

**Branch:** `app/watch-cancel-off`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
