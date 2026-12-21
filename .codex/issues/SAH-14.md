---
id: SAH-14
title: "CR: allow physio.ack_age_s so the contract validator passes"
milestone: M1
zone: contracts
branch: contracts/physio-ack-age
profile: dev
---
# SAH-14 — CR: allow physio.ack_age_s so the contract validator passes

**Why:** validate.py fails on fixtures/physio.json; Pi and app already use ack_age_s.

**What:** Coordinator CR: add optional ack_age_s to physio.schema.json, bump to v1.6, update CONTRACT.md.

**Done when:** python3 contracts/pi-link/validate.py prints all ok.

**Refs:** MM-1; contracts/pi-link

**Branch:** `contracts/physio-ack-age`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
