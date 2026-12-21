---
id: SAH-38
title: "Benchmark all models concurrently on the Pi with the Hailo HAT"
milestone: M2
zone: models
branch: models/hailo-bench
profile: dev
---
# SAH-38 — Benchmark all models concurrently on the Pi with the Hailo HAT

**Why:** Hailo performance is unmeasured (ADR-001).

**What:** Concurrent face + distraction + fusion run with and without Hailo; latency and CPU.

**Done when:** End-to-end alert latency <500 ms recorded.

**Refs:** ADR-001; pi-performance-pipeline rule

**Branch:** `models/hailo-bench`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
