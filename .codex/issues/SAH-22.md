---
id: SAH-22
title: "Heart-rate storage disclosure and delete control (ADR-021)"
milestone: M1
zone: app
branch: app/hr-privacy
profile: dev
---
# SAH-22 — Heart-rate storage disclosure and delete control (ADR-021)

**Why:** Heart rate is stored by default; privacy docs must match and users need control.

**What:** Onboarding disclosure, Settings toggle, delete stored HR; update Security doc data inventory.

**Done when:** Delete removes all HR rows; toggle off stops new writes.

**Refs:** ADR-021; settings.ts:61; services/trips.ts:101

**Branch:** `app/hr-privacy`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
