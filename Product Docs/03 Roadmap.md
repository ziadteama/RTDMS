---
title: "03 Roadmap"
tags: [product-docs, roadmap]
status: draft
owner: unassigned
created: 2026-12-21
sources: [Subsystems/Sahi 1.0 Build Plan.md, Report/05 Conclusion/5.2 Phase Two Plan.md, Subsystems/Open Items and Next Steps.md, Subsystems/Project Log 2026-12.md]
---

**Purpose:** milestones, dependencies, release stages, exit criteria and risks.
**Audience:** team, supervisor.
**How to keep it current:** update after each phase demo.

**Work tracking:** Linear project [Sahi 1.0](https://linear.app/sahigp/project/sahi-10-9b42880b6117); issues use the **SAH-** prefix (for example SAH-12).

> **Dates set by the owner (2026-12-21):** each phase is about 3 weeks, but phases run as **overlapping parallel tracks**, not one after another. Milestones: **M0 Kickoff 2026-12-24 · M1 Trust foundation 2027-01-11 · M2 Premium first drive 2027-02-01 · M3 Emergency beta 2027-02-15 · M4 Coaching and footage 2027-03-01 · M5 Release 1.0 2027-03-15 · Driver pilot to 2027-04-15 · Defence 2027-05-31.** These M0–M5 are release milestones; they are not the crash-test replays M1–M5 in the Test Plan. Defence date and pilot dates are the owner's; the supervisor's calendar is not confirmed (assumption — confirm).

## Release stages
| Stage | Meaning | When |
|---|---|---|
| Internal alpha | APK + unit used by the team; phases 1–3 | M3, 2027-02-15 |
| Release 1.0 | signed APK + unit | M5, 2027-03-15 |
| Driver pilot | 10–20 volunteer drivers on the **APK** (also the Report Phase 3 dataset) | 2027-03-15 to 2027-04-15 |
| Google Play | after the pilot; apply for the `SEND_SMS` emergency exception before it ([[ADR-017 APK pilot then Google Play]]) | after 2027-04-15 |
| Defence | final validation and defence | 2027-05-31 |

## Timeline
```mermaid
gantt
    dateFormat YYYY-MM-DD
    title Sahi 1.0 (overlapping tracks, owner dates 2026-12-21)
    section App/Pi/Cloud
    M0 Kickoff                 :milestone, m0, 2026-12-24, 0d
    P1 Trust foundation (M1)   :p1, 2026-12-21, 21d
    P2 Premium first drive (M2) :p2, 2027-01-11, 21d
    P3 Emergency beta (M3)     :p3, 2027-01-25, 21d
    P4 Coaching and footage (M4) :p4, 2027-02-08, 21d
    P5 Release 1.0 (M5)        :p5, 2027-02-22, 21d
    Driver pilot               :pilot, 2027-03-15, 31d
    Defence                    :milestone, def, 2027-05-31, 0d
    section Report Phase 2 (models/validation)
    Hardware assembly + integration :h1, 2026-12-22, 28d
    Model optimisation on Pi        :m1, after h1, 56d
    Data collection + annotation    :d1, 2027-02-15, 56d
    Fusion + alert logic            :f1, 2027-01-15, 56d
    Validation + environmental test :v1, 2027-04-10, 40d
```

## Dependencies
```mermaid
flowchart LR
  P1[P1 pairing + contract fixes] --> P2[P2 UI + calibration]
  P1 --> P3[P3 SOS cloud + contact mode]
  P2 --> P4[P4 clips + coaching]
  P3 --> P5[P5 OTA + pilot]
  P4 --> P5
  HW[Pi assembled, camera + buzzer on unit] --> P2
  HW --> P4
  DATA[Driver dataset] --> VAL[Validation vs 85-90 %]
  P5 --> VAL
  ADR[Decided: phone SMS primary, 30 s countdown] --> P3
```
Report Phase 2 mapping: Hardware assembly → feeds P2/P4 (camera, buzzer, thermal); Model training/edge optimisation → models + Pi concurrent budget; Data collection → pilot; Fusion & alerts → `fusion/` + `pi/`, SOS replaces the report's GPS-hospital escalation (see BRD §7); Validation → P5.

## Phases: exit criteria and top risks
| Phase | Exit criteria | Top risks |
|---|---|---|
| P1 Trust foundation (M1, 2027-01-11) | `validate.py` green; `unresponsive` SOS accepted; pairing survives Pi restart and rejects a second phone; APK + demo | RISK-1 contract drift between app/pi/relay; Pi unexplained reboots (power supply) |
| P2 Premium first drive (M2, 2027-02-01) | new components render at target frame time; calibration on the unit; 2 h screen-off drive + reconnect on realme GT 6T | ColorOS background kill; Pi concurrent CPU/thermal unmeasured; UI looks generic |
| P3 Emergency beta (M3, 2027-02-15) | two-phone SOS: cancel, retry, offline, retraction; per-contact delivery rows; false-SOS replays (drops, impacts, sunglasses) pass | false SOS burns trust; SMS reliability in background; cloud cost/auth; Play `SEND_SMS` approval (for the Play release only); astra safety defects C1–C4 |
| P4 Coaching & footage (M4, 2027-03-01) | clips contain real frames, resumable; every score deduction explained; dispute works | Wi-Fi-for-video Android routing; clip consent; score fairness |
| P5 Release (M5, 2027-03-15; pilot to 2027-04-15) | signed OTA with rollback; data deletion; accessibility; battery check; pilot report vs BR-1…BR-12 | pilot recruitment/consent; accuracy <85% in sunglasses/night; schedule slip |
| Validation (Report Phase 5; before defence 2027-05-31) | ≥85–90% accuracy for eyes, gaze, phone; <500 ms end-to-end; −10…50 °C test | thermal throttling; limited dataset; false alarms |

Risk IDs are placeholders for the risk register (RISK-n), to be defined there.

## Not scheduled (open)
Fleet dashboard, iOS, Arabic UI, HR-based fatigue forecasting (needs the data-collection protocol in [[Open Items and Next Steps]]).
