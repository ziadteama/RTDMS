---
title: "ADR-007 Expo / React Native development build, Android only"
tags: [product-docs, adr]
status: accepted
date: 2026-11-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Mobile App]]; [[Project Log 2026-11]] (D3, D15)"
---

# ADR-007 Expo / React Native development build, Android only

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit a decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-11-21

## Context
Sahi needs silent SMS, calls, background sensors and BLE, and the team knows TypeScript.

## Decision
Build Sahi with Expo (SDK 58), React Native and strict TypeScript as a **development build** (not Expo Go) plus a local Kotlin module (`sahi-native`) for SMS, call and sensors. Android only (D3). APKs are built with Expo's cloud (EAS) because the dev machine has no Android SDK (D15).

## Alternatives considered
- iOS support: rejected — silent SMS/calls need Android and iOS no-internet Wi-Fi is fragile.
- Expo Go: cannot host the native module.

## Consequences
- Tested on a realme GT 6T.
- Every native feature needs a dev-build rebuild.

## Links
[[Mobile App]]; [[Project Log 2026-11]] (D3, D15)
