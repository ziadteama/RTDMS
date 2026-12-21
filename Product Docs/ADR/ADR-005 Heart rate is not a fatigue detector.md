---
title: "ADR-005 Heart rate is not a fatigue detector"
tags: [product-docs, adr]
status: accepted
date: 2026-11-23
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Physiology New Approach]]; [[Physiology Decision Log]]; [[HR Forecast Experiment 2026-11-29]]; [[Project Log 2026-11]] (D24)"
---

# ADR-005 Heart rate is not a fatigue detector

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-23

## Context
Project 1 planned HR/HRV as a confirming fatigue signal. Evidence: WESAD scored 0.545 (chance); on MPD-DF, HR 0.76 vs drive time alone 0.84, and HR on top of time added +0.006. 2026-11-29 forecast experiments: HR forecasting is coin-flip, HR + time ≈ time, wrist HRV unusable.

## Decision
Heart rate has only two live roles: a **vital-sign check** (emergency / unresponsive path) and a **quality gate**. The MPD-DF fatigue score runs in shadow mode (weight 0). Fusion never alerts on physiology alone. A 2 h drive-time break reminder replaces HR-based drowsiness.

## Alternatives considered
- Keep HR as a drowsiness confirmer (Project 1 design): rejected on evidence.
- Chest strap for clean ECG: parked by the user.

## Consequences
- Weakens the report's "multimodal reduces false positives" claim for HR; document honestly.
- Prior sleep (check-in in Sahi, Health Connect optional) is the candidate pre-drive signal.

## Links
[[Physiology New Approach]]; [[Physiology Decision Log]]; [[HR Forecast Experiment 2026-11-29]]; [[Project Log 2026-11]] (D24)
