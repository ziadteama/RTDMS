---
id: SAH-4
title: "Add CI: app, contracts, relay and Pi test gates"
milestone: M0
zone: Chore
branch: docs/ci
profile: dev
---
# SAH-4 — Add CI: app, contracts, relay and Pi test gates

**Why:** There is no CI (.github/workflows absent); every gate runs by hand.

**What:** GitHub Actions: app (npm ci, tsc --noEmit, eslint, jest), contracts (python3 contracts/pi-link/validate.py), relay (npm test), pi (Docker tests). Run on PRs to main.

**Done when:** A PR shows all four checks; a deliberately broken test fails the run.

**Refs:** Product Docs/09 Test Plan and QA Strategy.md, 11 Deployment and Handover.md §5

**Branch:** `docs/ci`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
