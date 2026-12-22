---
id: SAH-7
title: "SOS countdown must survive the app being killed (C1)"
milestone: M1
zone: app
branch: app/sos-durable
profile: safety
---
# SAH-7 — SOS countdown must survive the app being killed (C1)

**Why:** sos.tsx runs the countdown in component state and JS timers; process death or suspension can stop the SOS from ever sending.

**What:** Persist incident UUID, deadline and dispatch state atomically; run countdown + dispatch in a lifecycle-independent Android component (sahi-native foreground service); recover on restart.

**Done when:** Kill the process at five countdown offsets: recovery keeps the original deadline and UUID, zero duplicate sends, a cancelled incident never dispatches.

**Refs:** astra C1; app/src/app/sos.tsx:45-90; PRD FR-SOS, AC-SOS-5

**Branch:** `app/sos-durable`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
