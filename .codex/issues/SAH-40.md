---
id: SAH-40
title: "Cloud SMS provider as the second path, with delivery callbacks"
milestone: M3
zone: cloud
branch: relay/sms-provider
profile: dev
---
# SAH-40 — Cloud SMS provider as the second path, with delivery callbacks

**Why:** Phone SMS is primary; cloud SMS covers phones that can't send.

**What:** Pick provider (Egypt carrier test), authenticated callbacks, retries, no duplicate with phone SMS.

**Done when:** Test SMS to two Egyptian carriers delivered with callbacks recorded.

**Refs:** ADR-013

**Branch:** `relay/sms-provider`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
