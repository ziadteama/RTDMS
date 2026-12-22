---
id: SAH-39
title: "Cloud SOS API v2: install auth, emergencies, outbox, idempotency"
milestone: M3
zone: cloud
branch: relay/cloud-v2
profile: safety
---
# SAH-39 — Cloud SOS API v2: install auth, emergencies, outbox, idempotency

**Why:** Core of the second SOS path (ADR-018).

**What:** Per-install secret auth, POST/GET/cancel emergency, transactional outbox, idempotent client_id, rate limits, 24 h coordinate deletion.

**Done when:** OpenAPI contract tests pass; coordinates gone after 24 h in an audit test.

**Refs:** openapi/sos-service-v2.yaml; AC-ACC-1

**Branch:** `relay/cloud-v2`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
