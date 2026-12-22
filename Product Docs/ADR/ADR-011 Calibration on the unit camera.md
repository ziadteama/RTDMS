---
title: "ADR-011 Eye calibration runs on the unit's own camera"
tags: [product-docs, adr]
status: accepted
date: 2026-11-24
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Eye Calibration]]; [[Project Log 2026-11]] (D16, D34, 24 Nov entry)"
---

# ADR-011 Eye calibration runs on the unit's own camera

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-24 (assumption — confirm; #87–#89, contract v1.4)

## Context
On 22 Nov the phone camera measured open/closed EAR and sent `closed_ratio`. In the first camera + phone + watch run the app and unit ran separate timers, giving inverted eye values (open 0.06, closed 0.28).

## Decision
The Pi camera performs calibration; the phone only starts it. The unit publishes `calibration_step` and `calibration_left_s` (contract v1.4) and the app follows. The eyes-open reference is frozen at calibration, with no drowsiness verdict until eyes reopen (D34). The phone flow stays under Diagnostics only.

## Alternatives considered
- Phone-measured ratio (D16): raw EAR does not transfer between cameras; timers diverged.

## Consequences
- Fixed false "eyes closed" while upright; alerts silent during calibration.

## Links
[[Eye Calibration]]; [[Project Log 2026-11]] (D16, D34, 24 Nov entry)
