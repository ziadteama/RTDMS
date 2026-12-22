---
title: "ADR-004 Fusion owns alert decisions; models emit scores and quality"
tags: [product-docs, adr]
status: accepted
date: 2026-11-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "CLAUDE.md (Key invariants); [[Project Log 2026-11]] (D11, D24, D28); [[Pi Runtime]]"
---

# ADR-004 Fusion owns alert decisions; models emit scores and quality

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-21

## Context
Several models (face, distraction, physiology) run concurrently; alert logic scattered across them would be untestable and cause alert spam.

## Decision
Models emit scores plus a quality flag only. `fusion/decide()` alone maps them to alert patterns, runs per frame inside `pi/`, and accepts the IR pipeline's debounced `call` / `texting` flags (D11). Quality gates outputs but is never a model feature; bad input gives null, not a guess. Fusion ignores eating/drinking/food outputs (D28) and never alerts on physiology alone (D24).

## Alternatives considered
- Each model raises its own alerts: inconsistent thresholds, duplicated escalation.

## Consequences
- One place to test and tune thresholds (still fixed values today).
- One alert policy on the Pi and phone to stop repeated/overlapping alerts (contract v1.5, Nov 2026).

## Links
CLAUDE.md (Key invariants); [[Project Log 2026-11]] (D11, D24, D28); [[Pi Runtime]]
