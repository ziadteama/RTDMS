---
id: SAH-21
title: "Secure random install ID and SQLite foreign keys"
milestone: M1
zone: app
branch: app/install-id
profile: cheap
---
# SAH-21 — Secure random install ID and SQLite foreign keys

**Why:** getInstallId uses Math.random; PRAGMA foreign_keys is set after tables are created.

**What:** Use expo-crypto randomUUID; enable foreign_keys before schema creation.

**Done when:** Tests cover both.

**Refs:** LLD findings

**Branch:** `app/install-id`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
