---
title: "Product Docs — Sahi source of truth"
tags:
  - product-docs
  - index
status: draft
owner: unassigned
created: 2026-12-21
---

# Product Docs

**Purpose:** the single source of truth for what Sahi is, what we build, how it is designed, how we test it and how we ship it.
**Audience:** the team, the supervisor and every coding agent.
**How to keep it current:** every PR updates the docs it touches; see `.cursor/rules/product-docs.mdc` and the PR template. Drafted 2026-12-21 from the existing vault, code and research; items marked "(assumption — confirm)" still need an owner's decision.

## 1. Business and scope
- [[01 BRD - Vision]]: why Sahi exists, users, measurable goals (BR-n), constraints.
- [[02 SOW and Change Control]]: deliverables per phase, ownership zones, when a change needs a CR, an ADR or just a PR.
- [[03 Roadmap]]: milestones, dependencies, release stages, exit criteria.

## 2. Product and UX
- [[04 PRD - SRS]]: 64 functional requirements (FR-AREA-n), 15 non-functional requirements (NFR-n), 37 acceptance criteria (AC-), traceability.
- [[05 UX Flows and Wireframes]]: an index of `app/docs/ux` flows, which docs are stale, and specs for new screens.
- Brand: `Brand/` on branch `docs/brand` (voice, messaging, visual identity, logo).

## 3. Technical and architecture
- [[06 HLD - Architecture]]: system context, containers, data flows, trust boundaries.
- [[07 LLD - Data Model]]: phone, unit and cloud data, state machines, auth boundaries.
- [[08 API and Integration Specs]]: pi-link and SOS API, plus known mismatches MM-1 to MM-9. Also `openapi/sos-service-v2.yaml`.
- [[ADR Index]]: 15 decision records (ADR-001 to ADR-015) and the template.

## 4. Quality, security and delivery
- [[09 Test Plan and QA Strategy]]: test levels, TC ids, release gates. There is no CI yet.
- [[10 Security Privacy and Compliance]]: threat model (THR-n), data inventory, ethics, Play policy.
- [[11 Deployment and Handover]]: environments, deploy and rollback per component, monitoring, handover.

## Open decisions
- OD-1: should SMS be sent by the phone itself or by a cloud SMS provider as the main path? Google Play's `SEND_SMS` policy may decide this; see doc 10.
- OD-2: should the SOS countdown be 30 s or 45 s? The app currently defaults to 45 s.
- Logo concept: A, B or D (see `Brand/logo/concepts/contact-sheet.png`).

## Related
[[Sahi 1.0 Build Plan]] · [[Sahi 1.0 Astra Consult 2026-12-21]] · [[Project Log 2026-12]] · `reports/Driver safety companion apps.md`
