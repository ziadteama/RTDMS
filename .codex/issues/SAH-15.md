---
id: SAH-15
title: "Make the unit's HTTP ports consistent"
milestone: M1
zone: contracts
branch: contracts/ports
profile: cheap
---
# SAH-15 — Make the unit's HTTP ports consistent

**Why:** Contract says 8080; code uses 8090 (debug) and 8081 (incidents).

**What:** Decide final ports, update contract, pi config, systemd units, app defaults.

**Done when:** One port table in CONTRACT.md matches code and app.

**Refs:** MM-3

**Branch:** `contracts/ports`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
