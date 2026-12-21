---
title: "ADR-017 Distribute an APK for the driver pilot; Google Play later"
tags: [product-docs, adr]
status: accepted
date: 2026-12-21
supersedes: null
superseded_by: null
owner: unassigned
created: 2026-12-21
sources: "[[Project Log 2026-12]]; [[Sahi 1.0 Build Plan]]; [[Astra review 2026-12-21]]"
---

# ADR-017 Distribute an APK for the driver pilot; Google Play later

> **Purpose:** record one significant decision and why. **Audience:** team, supervisor, new agents. **How to keep it current:** never edit an accepted decision; supersede it with a new ADR and update [[ADR Index]].

**Status:** accepted · **Date:** 2026-12-21

## Context
Play restricts `SEND_SMS` to approved exceptions, and the Play location and foreground-service policies are reviewable ([[10 Security Privacy and Compliance]] C3–C7). The pilot (10–20 drivers, to 2027-04-15) must not wait on store review.

## Decision
The driver pilot uses a signed **APK** sideloaded to pilot drivers. **Google Play** comes after the pilot. Before the Play release, apply for the `SEND_SMS` emergency-alert exception and complete the permission declarations, and keep a build variant without `SEND_SMS` as a fallback.

## Alternatives considered
- Play first: review risk would gate the pilot.
- Internal testing track only: still needs Play policy declarations.

## Consequences
- Pilot builds have no store review, so release checks are ours ([[11 Deployment and Handover]]).
- Submit the `SEND_SMS` declaration early; its outcome decides whether phone-native SMS can ship on Play (see [[ADR-013 SOS by SMS plus push no WhatsApp]]).
- FCM needs Google services; SMS stays the universal path.

## Links
[[10 Security Privacy and Compliance]] C2–C8; [[03 Roadmap]]; [Play SMS policy](https://support.google.com/googleplay/android-developer/answer/10208820?hl=en)
