---
title: "02 SOW and Change Control"
tags: [product-docs, sow, change-control]
status: draft
owner: unassigned
created: 2026-12-21
sources: [Subsystems/Sahi 1.0 Build Plan.md, Subsystems/Orchestration Playbook.md, Subsystems/Coordination Board 2026-11.md, .cursor/rules/git-branching.mdc, models/README.md, contracts/pi-link/CONTRACT.md, contracts/sos-relay/CONTRACT.md]
---

**Purpose:** what the team delivers per phase, who owns which zone, how a deliverable is accepted, and how scope/contract changes are controlled.
**Audience:** team, supervisor, delegating agents.
**How to keep it current:** update phase rows when [[Sahi 1.0 Build Plan]] changes; assign owners only when a person agrees. Work is tracked in Linear project [Sahi 1.0](https://linear.app/sahigp/project/sahi-10-9b42880b6117) (SAH- issues). Milestone dates: [[03 Roadmap]].

## 1. Deliverables per phase
Each phase ends with an installable APK **and** a hardware demo ([[Sahi 1.0 Build Plan]]). Accepted against the PRD acceptance criteria (AC-…) and the Test Plan (TC-…) in this folder, and the existing `app/docs/` UX flows 1–9, lifecycle and validation D1–D12/M1–M5.

| Phase | Deliverables | Zones touched |
|---|---|---|
| 1 Trust foundation (M1, 2027-01-11) | fix `unresponsive` SOS kind, `physio.ack_age_s` schema, `PiHealth.contract`; secure pairing (button window, QR/typed code, one owner, revoke) surviving restart | app, pi, contracts |
| 2 Premium first drive (M2, 2027-02-01) | ProtectionDial/ReadinessStrip/ScoreArc/EventTimeline/DeliveryRow, onboarding, calibration, Drive + health screens; screen-off drive + reconnect | app, pi |
| 3 Emergency beta (M3, 2027-02-15) | rebuilt cloud SOS service on Cloud Run + Postgres reusing `relay/` (no WhatsApp), contact-only mode, alert-only push, `sos-relay` v2, emergency state machine; phone SMS primary + cloud second; 30 s countdown; watch cancel disabled | relay, app, contracts |
| 4 Coaching & footage (M4, 2027-03-01) | real clips (fix `jpeg=None`), resumable download, trip recap, explained scores, disputes | pi, app |
| 5 Release (M5, 2027-03-15) | signed OTA + rollback, data deletion, accessibility, battery check; APK driver pilot to 2027-04-15; Play release later | pi, app, relay |
| Throughout | models, fusion, validation data (Report Phase 2: 10–20 driver dataset, accuracy benchmarking, environmental tests) | models/*, fusion |

## 2. Ownership by zone
Branch prefix = zone ([`.cursor/rules/git-branching.mdc`](../.cursor/rules/git-branching.mdc), [`models/README.md`](../models/README.md)). One zone per branch/PR.

| Zone | Path | Owner per sources |
|---|---|---|
| `face/` | models/face | Youssef Medhat |
| `physio/` | models/physiology | Ziad Hesham |
| `phone/` | models/phone, models/distraction | unassigned (TBD in sources) |
| `fusion/` | fusion | Joint |
| `app/` | app (Sahi) | unassigned |
| `pi/` | pi (runtime) | unassigned |
| `relay/` | relay (cloud SOS) | unassigned |
| `contracts/` | contracts/pi-link, contracts/sos-relay | Coordinator, changes only through CR |
| `docs/` | shared docs, Product Docs | anyone |
| `meta/` | .cursor/rules, .github, skills | anyone |

Phases overlap as parallel tracks, so a deliverable may land before its phase's milestone date; the milestone date is the deadline. Agent roles (MAIN coordinator, orchestrators, Codex/agy delegates) per [[Orchestration Playbook]]; humans remain accountable.

## 3. Acceptance of deliverables
1. Gates pass: app `tsc` + `eslint` + `jest` + `expo-doctor`; Docker `verify` for models; `pi/` Docker tests; contracts `validate.py`.
2. Re-run by someone other than the author (MAIN re-runs before merge; "verified" vs "not verified" separated in reports).
3. Device/hardware checks on the realme GT 6T and the Pi for that phase (Test Plan TC-…).
4. Meets the phase exit criteria in [[03 Roadmap]] and linked AC-… in the PRD.
5. Supervisor acceptance for graduation milestones (process with Dr. Emad: assumption — confirm).

## 4. Change control — what needs what
| Change | Route |
|---|---|
| Edit within a zone, no shared-interface or scope effect | plain PR (one zone, "Reused / New and why", audience check for UI) |
| Change to `contracts/pi-link` or `contracts/sos-relay` (GATT, schemas, API) | **CR**: propose on the coordination board; other side ACKs; coordinator merges into `contracts/` and bumps the version; nobody codes against an un-ACKed change |
| Cross-zone shared shape not in `contracts/` (fusion JSON, sockets) | note under `Subsystems/` on a `docs/` branch + agreement before both sides implement |
| Decision with lasting effect (stack, architecture, policy: e.g. no WhatsApp, cloud SOS) | **ADR** in `Product Docs/ADR/` (ADR-nnn); also logged in the Project Log |
| Change to a BR, a phase's deliverables or dates | CR-style request to the coordinator + supervisor-visible note; update BRD/SOW/Roadmap in one `docs/` PR (assumption — confirm approver) |
| A change that is both (e.g. new SOS kind) | CR first (contract), ADR if it also changes policy, then PRs |

CR flow: propose → ACK by affected side → coordinator merges + version bump + changelog row in the contract → PRs. Board lives outside git (`~/RTDMS-coord/BOARD.md`), archived in [[Coordination Board 2026-11]]; a new board file for Dec is needed (assumption — confirm). Contract revision log example: pi-link v1.3 CR-CLOCK-PHYSIO.

## 5. Out-of-SOW
Anything in BRD §7. Hardware-only items needing user hands (watch checks, in-car tests) are tracked in [[Open Items and Next Steps]], not promised dates.
