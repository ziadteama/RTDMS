---
id: SAH-23
title: "Android 14-16 background rules: service types, Doze, exact alarms"
milestone: M1
zone: app
branch: app/android-background
profile: safety
---
# SAH-23 — Android 14-16 background rules: service types, Doze, exact alarms

**Why:** Monitoring and SOS rely on background execution that Android restricts.

**What:** Declare FGS types (location, connectedDevice), handle exact-alarm denial, Doze, background-start limits, Android 15 boot rules; surface loss of protection to the user.

**Done when:** Forced-idle and process-death tests pass on the realme GT 6T; protection-lost banner appears when blocked.

**Refs:** astra §2 Android; Security doc Play section

**Branch:** `app/android-background`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
