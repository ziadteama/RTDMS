---
id: SAH-19
title: "Require auth on the unit's HTTP endpoints and video stream"
milestone: M1
zone: pi
branch: pi/http-auth
profile: safety
---
# SAH-19 — Require auth on the unit's HTTP endpoints and video stream

**Why:** Pi HTTP server and MJPEG stream have no auth (THR-3).

**What:** Bearer token from pairing on all HTTP routes incl. /stream.mjpg; reject otherwise.

**Done when:** Unauthenticated curl gets 401 on every route.

**Refs:** THR-3

**Branch:** `pi/http-auth`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
