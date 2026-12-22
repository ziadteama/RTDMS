---
id: SAH-24
title: "Find why the Pi reboots itself"
milestone: M1
zone: pi
branch: pi/reboot-investigation
profile: dev
---
# SAH-24 — Find why the Pi reboots itself

**Why:** Pi rebooted 5 times on 23 Nov and twice on 22 Nov; power supply / 5 V rail suspected.

**What:** Log vcgencmd get_throttled and dmesg across a load run; test official 27 W supply; document fix.

**Done when:** 4-hour load run with no unexplained reboot.

**Refs:** Subsystems/Open Items and Next Steps.md

**Branch:** `pi/reboot-investigation`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
