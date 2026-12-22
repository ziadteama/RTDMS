---
id: SAH-47
title: "Incident clips with real video frames"
milestone: M4
zone: pi
branch: pi/clip-frames
profile: dev
---
# SAH-47 — Incident clips with real video frames

**Why:** main.py pushes jpeg=None into the ring buffer, so clips have no video.

**What:** Feed encoded camera frames into the ring; MP4 worker at low priority; benchmark impact on detection.

**Done when:** Clip plays with video; detection latency unchanged within 5%.

**Refs:** MM-9; pi/src/rtdms_pi/main.py

**Branch:** `pi/clip-frames`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
