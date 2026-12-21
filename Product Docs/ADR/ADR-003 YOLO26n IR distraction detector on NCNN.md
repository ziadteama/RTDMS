---
title: "ADR-003 YOLO26n IR distraction detector on NCNN"
tags: [product-docs, adr]
status: accepted
date: 2026-11-23
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Distraction Subsystem]]; [[Project Log 2026-11]] (D28, D33); [[Phone Subsystem]]"
---

# ADR-003 YOLO26n IR distraction detector on NCNN

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-23 (assumption — confirm adoption date)

## Context
The product camera is IR, so phone/drink/food detection must work on gray images, and run on the Pi CPU while Hailo is unavailable.

## Decision
Train a YOLO26n detector on gray (IR) images; combine with face mesh and YOLO26n-pose wrist keypoints under rules. Ship release models in git: **NCNN FP32 default**, INT8 mixed (~20 % faster on Pi, same accuracy within noise), and ONNX. A v2 action classifier (INT8 NCNN) runs on the Pi for call alerts. Texting and eating are not reported (D33); the eating/drinking/food model is not part of fusion (D28).

## Alternatives considered
- Phone classifier (`models/phone/`, State Farm weights): kept, superseded for the IR camera.
- YOLOv5 from the Project 1 plan: replaced by YOLO26n.

## Consequences
- Laptop CPU: FP32 28.3 ms, INT8 22.6 ms per frame; Pi concurrent bench numbers are in the subsystem note, not restated here.
- Drinking is display-only until validated.

## Links
[[Distraction Subsystem]]; [[Project Log 2026-11]] (D28, D33); [[Phone Subsystem]]
