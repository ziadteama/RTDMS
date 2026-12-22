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
- Brand: `Brand/` (voice, messaging, logo). App theme: **Headlights** ([[ADR-022 Headlights is the app theme]]), which replaces the palette and type in the Visual Identity Brief. Logo C "Night Road" and tagline "Stay Sahi." are decided ([[ADR-016 Brand identity logo C Night Road]]).

## 3. Technical and architecture
- [[06 HLD - Architecture]]: system context, containers, data flows, trust boundaries.
- [[07 LLD - Data Model]]: phone, unit and cloud data, state machines, auth boundaries.
- [[08 API and Integration Specs]]: pi-link and SOS API, plus known mismatches MM-1 to MM-9. Also `openapi/sos-service-v2.yaml`.
- [[ADR Index]]: 22 decision records (ADR-001 to ADR-022) and the template.

## 4. Quality, security and delivery
- [[09 Test Plan and QA Strategy]]: test levels, TC ids, release gates. There is no CI yet.
- [[10 Security Privacy and Compliance]]: threat model (THR-n), data inventory, ethics, Play policy.
- [[11 Deployment and Handover]]: environments, deploy and rollback per component, monitoring, handover.

## Decisions of 2026-12-21 (closed)
- OD-1 closed: the phone's own SMS is primary; cloud SMS + push second ([[ADR-013 SOS by SMS plus push no WhatsApp]]).
- OD-2 closed: crash SOS countdown 30 s, manual 10 s. The app still defaults to 45 s until issue "Set the SOS countdown to 30 seconds" lands.
- Logo: C "Night Road", tagline "Stay Sahi." ([[ADR-016 Brand identity logo C Night Road]]), refined to read as a road at small sizes.
- Distribution, cloud, push, watch cancel, heart-rate storage: [[ADR-017 APK pilot then Google Play]], [[ADR-018 Cloud Run plus Postgres reusing relay]], [[ADR-019 Alert-only push]], [[ADR-020 Watch cancel disabled until authenticated]], [[ADR-021 Heart rate stored on the phone by default with disclosure]].
- Owners: face = Youssef Medhat, physiology = Ziad Hesham; other zones unassigned. Dates: [[03 Roadmap]]. Work tracking: Linear project [Sahi 1.0](https://linear.app/sahigp/project/sahi-10-9b42880b6117), issues SAH-.
- Known safety defects (astra C1–C4) are listed in [[04 PRD - SRS]] §4; [[Astra review 2026-12-21]] holds the review.

## Related
[[Sahi 1.0 Build Plan]] · [[Sahi 1.0 Astra Consult 2026-12-21]] · [[Project Log 2026-12]] · `reports/Driver safety companion apps.md`
