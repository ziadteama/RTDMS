---
title: ADR Index
tags: [product-docs, adr, index]
status: draft
owner: unassigned
created: 2026-12-21
sources: [Subsystems/Project Log 2026-11.md, Subsystems/Project Log 2026-12.md, CLAUDE.md]
---

# ADR Index

> **Purpose:** list every architecture decision record. **Audience:** team, supervisor, agents. **How to keep it current:** add a row with each new ADR; change status when superseded.

**Rule: every new significant decision gets an ADR in the same PR.** Copy [[ADR-000 Template]].

| ID | Title | Status | Date | Link |
|---|---|---|---|---|
| ADR-001 | Raspberry Pi 5 with Hailo AI HAT+ as edge compute | accepted | 2026-05-01 | [[ADR-001 Raspberry Pi 5 plus Hailo edge compute]] |
| ADR-002 | MediaPipe Face Landmarker as the single face-signal source | accepted | 2026-09-20 | [[ADR-002 MediaPipe face landmarker single inference]] |
| ADR-003 | YOLO26n IR distraction detector on NCNN | accepted | 2026-11-23 | [[ADR-003 YOLO26n IR distraction detector on NCNN]] |
| ADR-004 | Fusion owns alert decisions; models emit scores and quality | accepted | 2026-11-21 | [[ADR-004 Fusion owns alert decisions]] |
| ADR-005 | Heart rate is not a fatigue detector | accepted | 2026-11-23 | [[ADR-005 Heart rate is not a fatigue detector]] |
| ADR-006 | Garmin FR265 as proof-of-concept wearable | accepted | 2026-11-23 | [[ADR-006 Garmin FR265 as PoC wearable]] |
| ADR-007 | Expo / React Native development build, Android only | accepted | 2026-11-21 | [[ADR-007 Expo React Native Android dev build]] |
| ADR-008 | Sahi is a consumer end-user product, English only (spoken alerts replaced by ADR-023) | accepted | 2026-11-21 | [[ADR-008 Consumer end-user product English only]] |
| ADR-009 | BLE first, HTTP fallback, Wi-Fi hotspot only for video | accepted | 2026-11-22 | [[ADR-009 BLE first HTTP fallback Wi-Fi for video]] |
| ADR-010 | Single GATT service for all phone characteristics | accepted | 2026-11-21 | [[ADR-010 Single GATT service]] |
| ADR-011 | Eye calibration runs on the unit's own camera | accepted | 2026-11-24 | [[ADR-011 Calibration on the unit camera]] |
| ADR-012 | SOS via WhatsApp first (Baileys relay), SMS as backup | superseded | 2026-11-22 | [[ADR-012 WhatsApp SOS via Baileys]] |
| ADR-013 | SOS by SMS to every contact plus push, no WhatsApp; phone SMS primary, cloud second; 30 s countdown (amended) | accepted | 2026-12-21 | [[ADR-013 SOS by SMS plus push no WhatsApp]] |
| ADR-014 | Cloud hosting allowed for SOS and push; trips, biometrics and footage stay on device | accepted | 2026-12-21 | [[ADR-014 Cloud for SOS push only on-device data]] |
| ADR-015 | SOS SMS is link-free: plain coordinates, one part | accepted | 2026-11-22 | [[ADR-015 Link-free SOS SMS]] |
| ADR-016 | Brand identity: logo C "Night Road", tagline "Stay Sahi." | accepted | 2026-12-21 | [[ADR-016 Brand identity logo C Night Road]] |
| ADR-017 | APK for the driver pilot; Google Play later | accepted | 2026-12-21 | [[ADR-017 APK pilot then Google Play]] |
| ADR-018 | Cloud SOS service on Cloud Run + Postgres, reusing `relay/` | accepted | 2026-12-21 | [[ADR-018 Cloud Run plus Postgres reusing relay]] |
| ADR-019 | Push carries the alert only; details fetched after sign-in | accepted | 2026-12-21 | [[ADR-019 Alert-only push]] |
| ADR-020 | Watch "I'm OK" cancel disabled until authenticated and incident-bound | accepted | 2026-12-21 | [[ADR-020 Watch cancel disabled until authenticated]] |
| ADR-021 | Heart rate stored on the phone by default, with disclosure and delete | accepted | 2026-12-21 | [[ADR-021 Heart rate stored on the phone by default with disclosure]] |
| ADR-022 | Headlights is the app theme; the Night Road logo stays (replaces the palette and type of ADR-016) | accepted | 2026-12-23 | [[ADR-022 Headlights is the app theme]] |
| ADR-023 | Alerts speak recorded Egyptian Arabic; screens stay English (replaces ADR-008 for spoken alerts) | accepted | 2026-12-23 | [[ADR-023 Recorded Egyptian Arabic alert voice]] |

Backfilled 2026-12-21 from the vault; dates marked "(assumption — confirm)" inside an ADR are inferred. Decision numbers (D1…D35) refer to [[Project Log 2026-11]].
