---
title: "ADR-001 Raspberry Pi 5 with Hailo AI HAT+ as edge compute"
tags: [product-docs, adr]
status: accepted
date: 2026-05-01
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "CLAUDE.md (Selected hardware); [[Raspberry Pi 5 Target]]; [[Distraction Subsystem]]"
---

# ADR-001 Raspberry Pi 5 with Hailo AI HAT+ as edge compute

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-05-01 (assumption — confirm day)

## Context
The unit must run face, distraction and fusion models concurrently, offline, with end-to-end alert latency <500 ms (CLAUDE.md, Report 1.3 and 3.4).

## Decision
Use a Raspberry Pi 5 (8 GB) with the Raspberry Pi AI HAT+ 26 TOPS (Hailo-8) as the only compute. All processing is local; no cloud inference.

## Alternatives considered
- Jetson-class boards or a phone-only pipeline: not selected in the final BOM (reasons not recorded in the sources — confirm).
- Pi 5 CPU only: kept as the working path today, see [[ADR-003 YOLO26n IR distraction detector on NCNN]].

## Consequences
- BOM about 22,895–23,320 EGP (CLAUDE.md).
- **Open:** the bench Pi has no Hailo endpoint (no `lspci` device, no `hailortcli`), so Hailo performance is unmeasured; models currently run on CPU (NCNN / LiteRT). The distraction detector ships an ONNX as Hailo DFC input.

## Links
CLAUDE.md (Selected hardware); [[Raspberry Pi 5 Target]]; [[Distraction Subsystem]]
