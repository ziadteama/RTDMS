---
title: "01 BRD / Vision — why Sahi exists"
tags: [product-docs, brd, vision]
status: draft
owner: unassigned
created: 2026-12-21
sources: [CLAUDE.md, Report/01 Introduction/1.3 Objective.md, Subsystems/Mobile App End-User Scope.md, Subsystems/Sahi 1.0 Build Plan.md, Subsystems/Project Log 2026-12.md, reports/Driver safety companion apps.md, Report/04 (BOM, feasibility, ethics)]
---

**Purpose:** state the business need, users, goals and limits of Sahi, with IDs (BR-n) the PRD, Test Plan and Roadmap cite.
**Audience:** team, supervisor (Dr. Emad Elsamahy), reviewers, anyone deciding scope.
**How to keep it current:** change a BR only via a CR/ADR (see [[02 SOW and Change Control]]); update metrics when measured; never mark a hardware result verified without a source.

## 1. Problem
- ~1.19–1.3M road deaths/year worldwide; drowsiness implicated in 3–30% of crashes. Egypt 2024 (CAPMAS): 5,260 killed, 76,362 injured, ~64% attributed to human factors (CLAUDE.md, report ch.1).
- Phone use and drowsiness take eyes off the road; after a crash, delay in telling someone costs lives.
- Existing apps fail on trust (7,500 low-rated reviews, 27 apps): pairing breaks, forced accounts/paywalls (even on SOS), unexplained scores, background kills ([[Driver safety companion apps]] in `reports/`). Egypt is not on Google's crash-detection list; Apple coverage unverified.

## 2. Vision
Sahi is an in-car driver-monitoring unit (Pi 5 + Hailo + IR camera + buzzer) plus a polished Android app that watches the driver, warns in time, and gets help if the driver cannot — with no account needed for safety features and nothing sensitive leaving the device. "A premium instrument built into your car, with the warmth of a wellness app" ([[Sahi 1.0 Build Plan]]).

## 3. Target users and market stance
| Segment | Role | Stage |
|---|---|---|
| Personal-car drivers in Egypt | primary user | **1.0** |
| Family / friends | SOS contacts (SMS; push if they have the app; contact-only mode) | **1.0** |
| Fleets, logistics, public transport, OEMs | B2B buyers per report §4 / SWOT | later, not built |

**Reconciliation:** the Project 1 report framed B2B (OEM/fleet) go-to-market. The End-User Scope decision (2026-11-21) made Sahi **consumer-first for the driver**; fleet/OEM needs a manager dashboard and a different consent model and is **out of scope for 1.0** ([[Mobile App End-User Scope]]). B2B stays the long-term commercial path (assumption — confirm; the supervisor-facing report text still says B2B).

## 4. Value proposition
Gap to own (from the competitor research, in order): (1) trusted driver-state alerts for a personal car with no account/fee; (2) a crash/unresponsive SOS that works where Pixel/Apple don't and survives a destroyed unit (phone owns the send); (3) a coaching score that explains itself and is never sold. Plus hardened pairing as a first-order feature.

## 5. Business requirements
| ID | Requirement | Metric / target | Source |
|---|---|---|---|
| BR-1 | Detect drowsiness (eye closure/PERCLOS) | ≥85–90% accuracy; <1 s latency; alert at 2–3 s closure | Report 1.3 |
| BR-2 | Detect gaze/head-pose off-road | ≥85–90% accuracy; flag >2 s | Report 1.3 |
| BR-3 | Detect phone use (and texting/drinking) | ≥85–90% accuracy; alert ≤1 s | Report 1.3 |
| BR-4 | Heart-rate/vitals as supporting signal + quality gate (not a fatigue detector) | stable BPM; no fatigue claim | Physiology New Approach, 2026-11-23 pivot |
| BR-5 | Fast, graded alerts | end-to-end <500 ms; Pi↔wearable trigger <100 ms | Report 1.3 / CLAUDE.md |
| BR-6 | Reliable pairing of phone and unit | pairing success rate ≥95% first try on the test phone; one-tap re-pair (assumption — confirm target) | competitor gap |
| BR-7 | Low, explainable false-alert rate | false-alert rate target set after field test; one-tap "wrong alert"; every score deduction explained (assumption — confirm number) | competitor gap |
| BR-8 | SOS that reaches contacts | SMS to every contact + push to contacts with the app; per-contact delivery shown; delivery success target e.g. ≥99% in two-phone tests (assumption — confirm); cancel/false-alarm retraction | Build Plan |
| BR-9 | Privacy by design | trips, biometrics, footage stay on phone/unit; only SOS content goes to Sahi's cloud; coordinates deleted after 24 h; full data deletion | Build Plan, ethics |
| BR-10 | No paywall or forced account for safety features | SOS, alerts, pairing work with anonymous install | competitor gap |
| BR-11 | Fairness and robustness | evaluated across age/gender/skin tone, glasses/sunglasses, day/night | Report ethics, §4.4 |
| BR-12 | Polished product quality | installable APK per phase; passes `app/docs` UX flows + validation (D1–D12, M1–M5) | Build Plan |

## 6. Constraints
- **Budget/BOM:** Pi 5 8 GB 13,000 EGP, AI HAT+ 26 TOPS 8,750, IR camera 1,050, sensor 95–520 → ~22.9–23.3k EGP (report §4.5). Cloud costs: small, unbudgeted (assumption — confirm).
- **Hardware:** Pi 5 + Hailo-8; Android only (realme GT 6T is the test phone); heart-rate source is a PoC sensor (Garmin), model inputs stay vendor-agnostic.
- **Privacy:** local/edge processing; cloud allowed only for SOS and push (decision 2026-12-21, supersedes "no cloud" in Project 1).
- **Regulation:** Egyptian rules on automated emergency messages are not a planning constraint (decision 2026-12-21).
- **Environment:** −10 °C to 50 °C, day/night.
- **Timeline:** B.Sc. graduation project; Project 2 is the implementation phase; submission date not in the sources — see [[03 Roadmap]] (assumption).
- **Team:** 5 students, one supervisor; agents (Codex/agy) implement from briefs.

## 7. Out of scope (1.0)
Fleet/OEM dashboard; iOS; WhatsApp SOS (retired); heart-rate fatigue detection; cloud storage of trips/footage; insurer/buyer score sharing; ADAS-style vehicle control; Arabic localisation (End-User Scope says English only — confirm for 1.0); GPS nearest-hospital auto-contact from the report's Phase 2 (reduced to SMS/push to personal contacts + tap-to-call 123; assumption — confirm).

## 8. Success metrics
BR-1…BR-12 targets above, plus: driver pilot completes first-drive setup unassisted; screen-off drive + reconnect survives 2 h on the test phone; two-phone SOS test passes cancel/retry/offline/retraction cases. Real values live in the Test Plan; none are verified yet.

## 9. Stakeholders
| Who | Interest |
|---|---|
| Team: Omar Khalifa, Youssef Medhat, Ziad Hesham (Teama), Malek Ahmed, Omar Deyaa | build & deliver |
| Dr. Emad Elsamahy | supervisor, acceptance of graduation deliverables |
| AASTMT Computer Engineering dept | assessment |
| Volunteer drivers (10–20) | data collection, pilot |
| SOS contacts | receive alerts |
| Future fleets/OEMs | later |

## 10. Open decisions
- Closed 2026-12-21: the phone's own SMS is the primary SOS path, cloud SMS + push second ([[ADR-013 SOS by SMS plus push no WhatsApp]]).
- SOS countdown: decided 30 s crash / 10 s manual on 2026-12-21; the code default (45 s) and `flow-5-sos.md` are being changed.
- Who sets up the unit in the car (driver vs installer); QR provisioning ([[Mobile App End-User Scope]] open questions).
