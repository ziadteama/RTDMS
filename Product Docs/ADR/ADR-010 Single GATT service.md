---
title: "ADR-010 Single GATT service for all phone characteristics"
tags: [product-docs, adr]
status: accepted
date: 2026-11-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[contract](../../../contracts/pi-link/CONTRACT.md); [[Project Log 2026-11]] (D5)"
---

# ADR-010 Single GATT service for all phone characteristics

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-21

## Context
`bless` 0.2.6 advertised the first service and dropped a second one from the GATT table (observed 2026-11-08).

## Decision
One GATT service (the Garmin one) carries every phone characteristic. A contract change request may split them later.

## Alternatives considered
- Separate phone service: dropped by `bless`.

## Consequences
- Contract is coordinator-owned; changes go through a CR. Whether `bless` on BlueZ 5.82 keeps all characteristics was an open question in the contract note.

## Links
[contract](../../../contracts/pi-link/CONTRACT.md); [[Project Log 2026-11]] (D5)
