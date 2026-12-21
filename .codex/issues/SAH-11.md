---
id: SAH-11
title: "Set the SOS countdown to 30 seconds"
milestone: M1
zone: app
branch: app/sos-30s
profile: dev
---
# SAH-11 — Set the SOS countdown to 30 seconds

**Why:** Owner decision 21 Dec: 30 s. Code default is 45 s (settings.ts:68), flow-5 says 45 s.

**What:** Change default, migrate stored settings, update flow-5-sos.md, PRD and tests.

**Done when:** Fresh install and upgraded install both show 30 s.

**Refs:** ADR-013; app/src/state/settings.ts:68

**Branch:** `app/sos-30s`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
