---
id: SAH-10
title: "Reconcile crash detection timing and threshold (C4)"
milestone: M1
zone: app
branch: app/crash-timing
profile: safety
---
# SAH-10 — Reconcile crash detection timing and threshold (C4)

**Why:** PRD promises ~6 s to countdown; detector allows 5 s stop + 3 s GPS confirm; PRD says >=4 g, HLD/LLD say >4 g.

**What:** Decide target (astra proposes countdown within 9 s of impact) and threshold; align detector.ts, PRD, HLD, LLD; add replay test.

**Done when:** Across replay set, countdown starts within the agreed bound; docs and code state the same threshold.

**Refs:** astra C4; app/src/crash/detector.ts:50-160; NFR-2

**Branch:** `app/crash-timing`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
