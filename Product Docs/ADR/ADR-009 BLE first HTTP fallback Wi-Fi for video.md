---
title: "ADR-009 BLE first, HTTP fallback, Wi-Fi hotspot only for video"
tags: [product-docs, adr]
status: accepted
date: 2026-11-22
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Phone-Pi Link]]; [[Project Log 2026-11]] (D1, D2, D17–D20); [contract](../../../contracts/pi-link/CONTRACT.md)"
---

# ADR-009 BLE first, HTTP fallback, Wi-Fi hotspot only for video

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-22

## Context
A Wi-Fi-only link is fragile on Android (no-internet networks) and the app silently lost crash detection when the hotspot dropped.

## Decision
Hybrid link: Bluetooth LE for alerts, heart data, settings and the crash trigger; the Pi hotspot (or Tailscale in dev) only for live video and clips; HTTP remains the fallback (D1, D17). Bluetooth tethering rejected (D2). Rates (contract v1.2): alert on change + 1 Hz keep-alive, status 1 Hz, physio ≤1 Hz, phone stale after 3 s, no HTTP polling while BLE is online. Dev is open pairing; a pairing mode is deferred (D20).

## Alternatives considered
- Wi-Fi/HTTP only: the original app.
- Bluetooth tethering: apps cannot enable it, too slow for preview.

## Consequences
- Pi budget: BLE ≤2 % of one core, ≤25 MB RSS, alert p95 ≤300 ms (D18). Bluetooth runs on the Pi; partly checked on the phone. **Wi-Fi-only-for-video is not built.**

## Links
[[Phone-Pi Link]]; [[Project Log 2026-11]] (D1, D2, D17–D20); [contract](../../../contracts/pi-link/CONTRACT.md)
