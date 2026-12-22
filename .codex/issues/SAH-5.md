---
id: SAH-5
title: "Scaffold the cloud SOS service v2 in relay/"
milestone: M0
zone: cloud
branch: relay/cloud-v2
profile: dev
---
# SAH-5 — Scaffold the cloud SOS service v2 in relay/

**Why:** relay/ still sends WhatsApp via Baileys; ADR-013/018 retire that and move to Cloud Run + Postgres.

**What:** Remove Baileys and WhatsApp code; add Dockerfile for Cloud Run, Postgres migration (schema from LLD), v2 route skeletons from openapi/sos-service-v2.yaml; keep existing auth/rate-limit/idempotency tests passing or ported.

**Done when:** npm test passes; no 'baileys' in package.json; container starts locally against Postgres.

**Refs:** Product Docs/07 LLD, 08 API, openapi/sos-service-v2.yaml, ADR-018

**Branch:** `relay/cloud-v2`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
