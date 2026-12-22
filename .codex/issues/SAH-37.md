---
id: SAH-37
title: "Fix the black-flask drinking miss with IR crops and retrain"
milestone: M2
zone: models
branch: distraction/black-flask
profile: dev
---
# SAH-37 — Fix the black-flask drinking miss with IR crops and retrain

**Why:** Drinking from a black flask is missed.

**What:** Collect IR crops, retrain YOLO26n drink class, export NCNN, benchmark on Pi.

**Done when:** Black-flask clip detected; no regression on test set.

**Refs:** Distraction Subsystem

**Branch:** `distraction/black-flask`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
