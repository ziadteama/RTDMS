---
id: SAH-35
title: "Wi-Fi only for video, bound to the unit's network"
milestone: M2
zone: app
branch: app/wifi-video
profile: dev
---
# SAH-35 — Wi-Fi only for video, bound to the unit's network

**Why:** Android 'no internet' prompts break every Wi-Fi-only dashcam app.

**What:** Join unit hotspot only for live view/clips via WifiNetworkSpecifier + bindProcessToNetwork; keep mobile data for cloud.

**Done when:** Live view works while cloud requests still succeed over mobile data.

**Refs:** ADR-009

**Branch:** `app/wifi-video`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
