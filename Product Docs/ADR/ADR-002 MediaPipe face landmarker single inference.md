---
title: "ADR-002 MediaPipe Face Landmarker as the single face-signal source"
tags: [product-docs, adr]
status: accepted
date: 2026-09-20
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Face Subsystem]]; [[Project Log 2026-11]] (D31); CLAUDE.md"
---

# ADR-002 MediaPipe Face Landmarker as the single face-signal source

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-09-20

## Context
EAR, blink, PERCLOS, gaze and head pose all derive from face landmarks; running several models would cost Pi CPU (CLAUDE.md: concurrent Pi cost is a standing rule).

## Decision
Compute all face signals from **one** MediaPipe Face Landmarker inference per frame. On the Pi the LiteRT runtime is used instead of the MediaPipe framework to avoid the Python-version blocker. `models/face/` adopted 2026-09-20.

## Alternatives considered
- Separate eye, gaze and head-pose models: more inference cost per frame.
- Legacy `mp.solutions` API: dev machines use the Tasks API (>=1.0).

## Consequences
- Cheap, one inference feeds all face outputs.
- Face crop must be taken from the full-resolution frame for a far driver (2026-11-23, D31).
- Bad input yields null / `UNAVAILABLE`, never a guess.

## Links
[[Face Subsystem]]; [[Project Log 2026-11]] (D31); CLAUDE.md
