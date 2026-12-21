---
id: SAH-2
title: "Record the 21 Dec decisions as ADRs and update the docs"
milestone: M0
zone: docs
branch: docs/product-docs
profile: dev
---
# SAH-2 — Record the 21 Dec decisions as ADRs and update the docs

**Why:** The owner settled 11 open decisions on 21 Dec 2026; docs still show them as open.

**What:** Amend ADR-013 (phone SMS primary, cloud SMS + push second, 30 s countdown). Add ADR-016 brand (logo C Night Road, tagline 'Stay Sahi.'), ADR-017 APK pilot then Play, ADR-018 Cloud Run + Postgres reusing relay/, ADR-019 push = alert only, ADR-020 watch cancel off, ADR-021 heart rate stored by default. Update PRD, Security, Roadmap and Product Docs index; fix astra's consistency list (countdown, automatic trips, biometrics, push privacy, retention, LLD §4.3 ref).

**Done when:** ADR Index lists ADR-016..021; no doc says 'open decision' for OD-1/OD-2; grep finds no '45 s' default claims.

**Refs:** Product Docs/ADR, Product Docs/Reviews/Astra review 2026-12-21.md

**Branch:** `docs/product-docs`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
