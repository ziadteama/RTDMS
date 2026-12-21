---
id: SAH-17
title: "Secure pairing on the unit; remove Bluetooth open mode"
milestone: M1
zone: pi
branch: pi/secure-pairing
profile: safety
---
# SAH-17 — Secure pairing on the unit; remove Bluetooth open mode

**Why:** The unit runs BLE dev open mode: any phone in range can read data and send commands (THR-1).

**What:** Pairing window opened by a physical button; QR or typed code; single owner; revoke; token enforced on all writes; no --ble-open in production units.

**Done when:** Unpaired phone is rejected for reads and writes; pairing survives a restart; revoke works.

**Refs:** THR-1; Subsystems/Phone-Pi Link.md; ADR-009

**Branch:** `pi/secure-pairing`

Snapshot of the Linear issue taken on 2026-12-21. If Linear says something different, Linear wins: the owner pastes the newer text.
