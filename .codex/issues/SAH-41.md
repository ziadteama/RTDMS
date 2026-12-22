---
id: SAH-41
title: "Push notifications to contacts (alert only)"
milestone: M3
zone: cloud
branch: relay/push
profile: dev
---
# SAH-41 — Push notifications to contacts (alert only)

**Why:** ADR-019: push says an SOS happened; details after sign-in.

**What:** FCM HTTP v1 via Firebase Admin; expo-notifications in app with channels; tap opens emergency inbox.

**Done when:** Contact phone receives push within 10 s; payload has no name or location.

**Refs:** ADR-019

**Branch:** `relay/push`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
