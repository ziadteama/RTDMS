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
**How to keep it current:** update after each phase demo; dates are placeholders until the graduation calendar is confirmed.

> **Assumptions (confirm):** start 2026-12-21; ~3 weeks per Sahi phase; final defence/submission ≈ end of May 2027 (Project 1 report was dated May 2026; Project 2 calendar not in sources). Dates below are planning guesses, not commitments.

## Release stages
| Stage | Meaning | When |
|---|---|---|
| Internal alpha | APK + unit used by the team; phases 1–3 | after Phase 3 (~Feb 2027) |
| Driver pilot | 10–20 volunteer drivers (also the Report Phase 3 dataset) | Phase 5 (~Apr 2027) |
| 1.0 | polished APK + unit, final validation, defence | ~May 2027 |

## Timeline
```mermaid
gantt
    dateFormat YYYY-MM-DD
    title Sahi 1.0 (dates are assumptions)
    section App/Pi/Cloud
    P1 Trust foundation        :p1, 2026-12-22, 21d
    P2 Premium first drive     :p2, after p1, 28d
    P3 Emergency beta          :p3, after p2, 28d
    P4 Coaching and footage    :p4, after p3, 28d
    P5 Release + driver pilot  :p5, after p4, 35d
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
  ADR[Open decisions: SMS path, countdown] --> P3
```
Report Phase 2 mapping: Hardware assembly → feeds P2/P4 (camera, buzzer, thermal); Model training/edge optimisation → models + Pi concurrent budget; Data collection → pilot; Fusion & alerts → `fusion/` + `pi/`, SOS replaces the report's GPS-hospital escalation (see BRD §7); Validation → P5.

## Phases: exit criteria and top risks
| Phase | Exit criteria | Top risks |
|---|---|---|
| P1 Trust foundation | `validate.py` green; `unresponsive` SOS accepted; pairing survives Pi restart and rejects a second phone; APK + demo | RISK-1 contract drift between app/pi/relay; Pi unexplained reboots (power supply) |
| P2 Premium first drive | new components render at target frame time; calibration on the unit; 2 h screen-off drive + reconnect on realme GT 6T | ColorOS background kill; Pi concurrent CPU/thermal unmeasured; UI looks generic |
| P3 Emergency beta | two-phone SOS: cancel, retry, offline, retraction; per-contact delivery rows; false-SOS replays (drops, impacts, sunglasses) pass | false SOS burns trust; SMS reliability in background; cloud cost/auth; open SMS-path and countdown decisions |
| P4 Coaching & footage | clips contain real frames, resumable; every score deduction explained; dispute works | Wi-Fi-for-video Android routing; clip consent; score fairness |
| P5 Release | signed OTA with rollback; data deletion; accessibility; battery check; pilot report vs BR-1…BR-12 | pilot recruitment/consent; accuracy <85% in sunglasses/night; schedule slip |
| Validation (Report Phase 5) | ≥85–90% accuracy for eyes, gaze, phone; <500 ms end-to-end; −10…50 °C test | thermal throttling; limited dataset; false alarms |

Risk IDs are placeholders for the risk register (RISK-n), to be defined there.

## Not scheduled (open)
Fleet dashboard, iOS, Arabic UI, HR-based fatigue forecasting (needs the data-collection protocol in [[Open Items and Next Steps]]).
