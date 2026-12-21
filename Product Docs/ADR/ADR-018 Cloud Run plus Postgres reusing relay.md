---
title: "ADR-018 Cloud SOS service on Cloud Run + Postgres, reusing `relay/`"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Astra review 2026-12-21]]"
---

# ADR-018 Cloud SOS service on Cloud Run + Postgres, reusing `relay/`

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
[[ADR-013 SOS by SMS plus push no WhatsApp]] needs a server for contact push and cloud SMS. `relay/` already has Node/TypeScript code, Docker, validation and tests, but its WhatsApp/Baileys path is retired and its auth uses a shared bearer key.

## Decision
Rebuild `relay/` as the cloud SOS service on **Cloud Run + managed Postgres** (with a queue for sends and Secret Manager), reusing its code, Docker setup, validation and tests. Drop Baileys and the shared key; add per-install auth and `contracts/sos-relay` v2. Direct FCM HTTP v1 for push.

## Alternatives considered
- New service from scratch: throws away tested code.
- Keep the in-memory/SQLite relay: loses state, no idempotency.
- A different host: no reason given; Cloud Run fits a small team (assumption — confirm).

## Consequences
- Cost and abuse controls are required (daily cap, quotas, OTP spend limits).
- Cloud is limited to SOS and push data ([[ADR-014 Cloud for SOS push only on-device data]]).
- Region choice affects data-protection duties (assumption — confirm).

## Links
[[Sahi 1.0 Build Plan]]; [[08 API and Integration Specs]]; `openapi/sos-service-v2.yaml`; [[06 HLD - Architecture]]
