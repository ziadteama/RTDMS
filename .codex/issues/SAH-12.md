---
id: SAH-12
title: "Make the 'unresponsive' SOS kind valid end to end"
milestone: M1
zone: app
branch: app/sos-kind
profile: dev
---
# SAH-12 — Make the 'unresponsive' SOS kind valid end to end

**Why:** App sends kind 'unresponsive'; relay v1 and incident_request accept only crash/manual, so the cloud path returns 400.

**What:** Add 'unresponsive' to sos-service v2 and pi-link incident_request (CR), relay validation and tests.

**Done when:** Unresponsive SOS reaches the cloud and is accepted in an integration test.

**Refs:** MM-5; relay/src/domain/validate.ts:36; app/src/services/sos-channels.ts:130

**Branch:** `app/sos-kind`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
