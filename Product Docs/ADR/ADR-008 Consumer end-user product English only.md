---
title: "ADR-008 Sahi is a consumer end-user product, English only"
tags: [product-docs, adr]
status: accepted
date: 2026-11-21
supersedes: null
superseded_by: "[[ADR-023 Recorded Egyptian Arabic alert voice]] (spoken alerts only)"
owner: unassigned
created: 2026-12-21
sources: "[[Mobile App End-User Scope]]; [[Project Log 2026-11]] (D8, D9)"
---

# ADR-008 Sahi is a consumer end-user product, English only

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-21

## Context
The first design looked like an engineer's dashboard (Pi health, thresholds, restart buttons).

## Decision
Sahi is a consumer-grade product for the driver, not an admin tool. Tabs: Drive, Trips, Settings; engineer features move to hidden Diagnostics. The app is **English only**: no Arabic, no RTL (user decision, D8). Fleet dashboards are out of scope.

## Alternatives considered
- Admin/engineering app: rejected.
- Arabic/RTL: not now.

## Consequences
- Sensitivity Low/Normal/High replaces raw thresholds.
- Not yet validated with real drivers.

## Links
[[Mobile App End-User Scope]]; [[Project Log 2026-11]] (D8, D9)
