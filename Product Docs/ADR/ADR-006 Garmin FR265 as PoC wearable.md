---
title: "ADR-006 Garmin FR265 as proof-of-concept wearable"
tags: [product-docs, adr]
status: accepted
date: 2026-11-23
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Physiology New Approach]]; [[Project Log 2026-11]] (D27, 29 Nov entry)"
---

# ADR-006 Garmin FR265 as proof-of-concept wearable

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-23

## Context
The MAX30102 bracelet and vibration motor were the Project 1 plan; a smartwatch gives a ready HR stream, wrist vibration and an "I'm OK" confirmation.

## Decision
Use the Garmin FR265 in place of the MAX30102 bracelet and vibration motor (D27). On 2026-11-29 the user clarified it is a **proof-of-concept sensor, not the product**: model inputs stay vendor-agnostic, with no Garmin-proprietary metrics.

## Alternatives considered
- MAX30102 wristband (original BOM): replaced.
- Chest strap: parked.

## Consequences
- Models train/judge on Garmin-like 1 Hz HR, not clean ECG.
- A production sensor is still to be chosen (assumption — confirm).

## Links
[[Physiology New Approach]]; [[Project Log 2026-11]] (D27, 29 Nov entry)
