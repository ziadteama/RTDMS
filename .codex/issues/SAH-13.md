---
id: SAH-13
title: "Add the required `contract` field to PiHealth"
milestone: M1
zone: app
branch: app/pihealth-contract
profile: dev
---
# SAH-13 — Add the required `contract` field to PiHealth

**Why:** health.schema.json requires `contract`; app type omits it.

**What:** Update app/src/pi/types.ts and parser; show contract version in Diagnostics.

**Done when:** tsc passes; parser test with fixture health.json passes.

**Refs:** MM-2

**Branch:** `app/pihealth-contract`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
