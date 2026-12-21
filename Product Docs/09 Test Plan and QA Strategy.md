---
title: "09 Test Plan and QA Strategy"
tags: [product-docs, quality, test-plan]
status: draft
owner: unassigned
created: 2026-12-21
sources: [app/docs/VALIDATION.md, app/docs/EVIDENCE.md, Agent Guide.md, Subsystems/Sahi 1.0 Build Plan.md, Subsystems/Dev Environment and Test Devices.md, Subsystems/HIL Test Campaign.md, Subsystems/Project Log 2026-12.md, CLAUDE.md, Report/ (1.3 Objective, 5.2 Phase Two Plan)]
---

# 09 Test Plan and QA Strategy

**Purpose:** say what is tested at which level, what must pass before each Sahi 1.0 phase ships, and what counts as evidence.
**Audience:** developers, reviewers, whoever runs the driver pilot.
**How to keep it current:** when a gate command, test count or phase changes, edit the tables here and the detail docs they link (`app/docs/VALIDATION.md`, `app/docs/EVIDENCE.md`). Do not copy results in here; link to dated evidence.

## 1. Principles

1. **Read the output, not the exit code.** A gate that returns 0 is not evidence until you have seen it run and check what you think it checks (a `| tail -3` can clip the summary; a Docker command can no-op if the daemon is down). See [[Agent Guide]] §4 and `app/docs/EVIDENCE.md`.
2. **Measure on the real target.** Docker x86 is the fallback, not the result. Any number produced only in Docker carries a caveat until re-measured on the Pi 5 / phone. Tailscale links are for function, never for latency.
3. **Never trust a delegate's "N passed".** Re-run the gate yourself before marking a work package done.
4. **One data point is not a fix.** Sweep the parameter (loss rate, lighting, speed) before closing a defect.
5. **Record methodology corrections visibly** (callout), not by silently replacing a number.
6. **Models report, fusion decides.** Tests assert no threshold on a raw model score lives in the app.

## 2. CI status

**No CI exists.** `.github/workflows/` is absent in the repo (checked 2026-12-21). Every gate below is run by hand, by the developer or by the Opus verifier in the delegation loop ([[Orchestration Playbook]]). Recommended minimum CI is in [[11 Deployment and Handover]] §5 (RISK: regressions can merge unnoticed — assumption, confirm).

## 3. Test levels per component

| Component | Level | Command (from repo root) | Pass | ID |
|---|---|---|---|---|
| `models/physiology` | unit + replay | `cd models/physiology && docker compose run --rm verify` | pytest, ruff, strict mypy all clean (Python 3.11, Docker canonical) | TC-MOD-PHY |
| `models/face` | unit | `cd models/face && docker compose run --rm verify` (or `pip install -e ".[dev]" && pytest`) | suite passes | TC-MOD-FACE |
| `models/distraction` | unit + benchmark | repo scripts under `models/distraction/` (see [[Distraction Subsystem]]); benchmarks on gray/IR images | accuracy vs target in §6; Pi FPS pending | TC-MOD-DIS |
| `models/phone` | unit | see [[Phone Subsystem]]; Pi concurrent bench pending, AUC deferred | — | TC-MOD-PHN |
| `fusion/` | unit | `cd fusion && PYTHONPATH=src pytest` | all pass; same inputs give same alert pattern (pure `decide()`) | TC-FUS |
| `pi/` | unit + integration (fakes for BLE, camera, GPIO) | `cd pi && docker compose run --rm verify` (pytest, ruff, mypy --strict) | 207 tests pass per CLAUDE.md — re-read the count each run | TC-PI |
| `app/` | static + unit/replay | `cd app && npx tsc --noEmit && npx eslint . && npx jest` | 0 TS errors, 0 lint problems (incl. React Compiler rules), all suites pass; real-recording replay **ran**, not skipped; 51 test files at 2026-12-21 | TC-APP |
| `app/` | project health | `npx expo-doctor` (`NODE_USE_ENV_PROXY=1` behind a proxy) | all checks pass | TC-APP-DOC |
| `app/` | Android build | `npx expo prebuild -p android && cd android && ./gradlew assembleDebug`; or `eas-cli build --profile development` | `BUILD SUCCESSFUL`, APK produced | TC-APP-BLD |
| `app/` | grep gates | the five greps in `app/docs/VALIDATION.md` §1 (no hardcoded styles, no thresholds on model scores, network only to Pi/cloud, audience check) | expected hits only. **The "no network beyond the Pi" gate must be rewritten for the cloud SOS client** (assumption — confirm) | TC-APP-GRP |
| `relay/` (to be rebuilt as cloud SOS service) | unit | `cd relay && npx tsc --noEmit && npx eslint . && npx vitest run` | all pass; today tests use a fake WhatsApp transport and a dry-run instance | TC-RLY |
| cloud SOS (new) | unit + integration + contract | to be defined with the rebuild: idempotency, rate limit, retry, delivery states, 24 h coordinate deletion | see §5 | TC-CLD |
| `contracts/` | schema + fixtures | `python3 contracts/pi-link/validate.py` (needs `jsonschema`) | all fixtures validate | TC-CON |

**Known failing gate (2026-12-21):** `validate.py` **fails on `fixtures/physio.json`** — the Pi and app use `ack_age_s`, the schema does not allow it ([[Project Log 2026-12]]). Phase 1 fixes this together with `PiHealth.contract` and the `unresponsive` SOS kind. Contracts change only through a CR on the coordination board.

## 4. Device checks and manual tests (phone)

Defined in `app/docs/VALIDATION.md` §3–4; reused here, not duplicated. Run on a mid-range Android, release build, not Expo Go. Primary phone: realme GT 6T; keep the Android 10 / no-GMS path (HUAWEI FRL-L22) in mind for the no-FCM fallback.

| ID | Check | Phase it gates |
|---|---|---|
| D1 | frame rate on Drive ≤ 5 % janky | 2 |
| D2 | no re-renders when values do not change | 2 |
| D3 | reduce motion honoured | 5 |
| D4 | driving lock above 10 km/h | 2 |
| D5 | Diagnostics hidden from end users | 1 |
| D6 | pairing flow | 1 (must be rewritten for the pairing window; today it is QR/typed code) |
| D7 | unit offline / reconnect | 2 |
| D8 | alerts with the screen off | 2 |
| D9 | background crash detection survives screen-off | 2 |
| D10 | SOS end to end | 3 (**today's text says WhatsApp relay + SMS; rewrite to SMS + push**) |
| D11 | calibration | 2 |
| D12 | delete all data | 5 (extend to cloud deletion) |
| M1 | drop test | 3 |
| M2 | speed bumps, ≥ 30 min city, 0 countdowns | 3 |
| M3 | hard braking ×10, 0 countdowns | 3 |
| M4 | loose phone (documented limit; mount required) | 3 |
| M5 | real Pi clip appears in Trips, plays, downloads | 4 |

Map to TC ids as `TC-DEV-D<n>` and `TC-MAN-M<n>`.

## 5. New test cases the Sahi 1.0 plan requires (not yet written)

| ID | Test | Pass |
|---|---|---|
| TC-SOS-1 | Two-phone SOS end to end: driver phone → SMS + push to a second phone with the app | contact sees SOS with live location in both channels |
| TC-SOS-2 | Cancel inside the countdown, and the retraction message after a sent SOS | nobody is left believing a false SOS |
| TC-SOS-3 | Offline: no data at crash time | phone's own SMS still goes (if kept as primary — open decision) |
| TC-SOS-4 | Retry / idempotency: same `client_id` sent twice | one delivery per contact |
| TC-SOS-5 | Rate limit and abuse: burst of requests, unregistered contact | 429 / reject, no SMS sent |
| TC-SOS-6 | SOS countdown length (decided 30 s crash, 10 s manual) | the chosen value equals the UX flow doc and the code |
| TC-SOS-7 | Replay drops, impacts and sunglasses against SOS triggers **before automatic escalation is turned on** | no unintended trigger |
| TC-LIFE-1 | Two-hour screen-off drive with heartbeat logs on the realme phone | foreground service alive, no gaps |
| TC-PERF-1 | Dial and timeline prototype: frame time and battery | within D1; battery figure recorded |
| TC-SEC-1 | Pairing: a phone without a token cannot read or write private characteristics; window closes after 2 min or first pairing; unpair invalidates the token; survives Pi restart | the six acceptance criteria in [[Phone-Pi Link]] |
| TC-OTA-1 | Signed update installs; unsigned/tampered rejected; failed boot rolls back | see [[11 Deployment and Handover]] |
| TC-CLIP-1 | Real frames in clips (fix `jpeg=None` in `pi/src/rtdms_pi/main.py`), resumable download | 25 s clip, 0 s at impact |
| TC-ACC-1 | Accessibility pass and battery check | Phase 5 |

## 6. Hardware bench and field tests (Pi 5 + Hailo + IR camera)

Detail and campaign design: [[HIL Test Campaign]], [[Raspberry Pi 5 Target]]. **Not verified on hardware unless a dated source says so** — camera, buzzer and hotspot parts have not run on the Pi (per CLAUDE.md).

| ID | Test | Target (Report §1.3 / CLAUDE.md) | Method |
|---|---|---|---|
| TC-HW-1 | Pi concurrency: all models + runtime + BLE at once | within CPU/memory budget; `vcgencmd get_throttled` clean before and after (`.cursor/rules/pi-performance-pipeline.mdc`) | run full pipeline ≥ 30 min |
| TC-HW-2 | End-to-end alert latency | < 500 ms overall | camera event → buzzer GPIO edge, scope or LED+camera |
| TC-HW-3 | Pi↔phone trigger delay over BLE | < 100 ms (bench numbers exist in [[Phone-Pi Link]]; re-measure on final build) | direct link, not Tailscale |
| TC-HW-4 | Eye closure / PERCLOS accuracy | ≥ 85–90 %, alert after 2–3 s closed, < 1 s latency | labelled recordings incl. glasses |
| TC-HW-5 | Gaze off-road > 2 s | ≥ 85–90 % | labelled gaze-zone clips |
| TC-HW-6 | Phone usage | ≥ 85–90 %, alert within 1 s | held-out set; distraction v2 (call, texting) |
| TC-HW-7 | Day / night / IR / glare | ≥ 85 % across lighting | recordings per condition |
| TC-HW-8 | Temperature −10 °C to 50 °C | no throttle shutdown, alerts still correct | chamber or hot-car soak (assumption — confirm facility) |
| TC-HW-9 | Fairness | accuracy reported by age, gender, skin tone, eyewear | pilot data (see [[10 Security Privacy and Compliance]]) |
| TC-HW-10 | Buzzer/vibration patterns per severity | five patterns audible in cabin | in-car walkthrough |
| TC-HW-11 | Heart rate: stable BPM, quality gate | vital signs only; not a fatigue detector | Garmin watch (a PoC sensor) on drivers |

## 7. Driver pilot (Phase 5)

10–20 volunteer drivers, consent first, varied age/gender/eyewear (Report data-collection plan). Measure: false alerts per hour (alert-fatigue risk), missed events in staged tests, calibration success, readability while driving, battery. Staged events are done parked or on closed roads, never by endangering the driver (assumption — confirm). Data stays on device; clips used for labelling need separate consent.

## 8. Release gates per phase ([[Sahi 1.0 Build Plan]])

Every phase ends with an installable APK and a hardware demo. Always required: TC-APP, TC-APP-DOC, TC-PI, TC-CON green, output read.

| Phase | Additional gates |
|---|---|
| 1 Trust foundation | TC-CON green (physio fixture fixed), `unresponsive` kind and `PiHealth.contract` fixed, TC-SEC-1, D5, D6 |
| 2 Premium first drive | D1–D4, D7–D9, D11, TC-LIFE-1, TC-PERF-1 on realme GT 6T |
| 3 Emergency beta | TC-SOS-1…7, TC-CLD, TC-RLY, D10, M1–M3 |
| 4 Coaching and footage | TC-CLIP-1, M5, score-explanation tests (versioned scores) |
| 5 Release | TC-OTA-1, D3, D12, TC-ACC-1, TC-HW-1…10, driver pilot, Play policy checklist in [[10 Security Privacy and Compliance]] |

## 9. Regression policy

- A bug fix adds a failing-first test (or a replay fixture) in the same PR.
- Safety-path code (crash detector, SOS state machine, fusion `decide()`, buzzer patterns) may not merge with a skipped or weakened test; threshold changes need a replay re-run and a dated entry in EVIDENCE.
- After merging a PR that adds a dependency, run `npm install` / rebuild (stale install makes the phone show "failed to load").
- Evidence dates: cite a number only with environment and date; re-run before quoting after code changes.
- Contract changes: CR on the coordination board, fixtures and `validate.py` updated in the same PR.

## 10. Automated vs manual

| Automated by script (manual trigger today; CI later) | Manual only |
|---|---|
| tsc, eslint, jest, vitest, pytest/ruff/mypy, validate.py, grep gates, Gradle build | D1–D12, M1–M5, all TC-HW, TC-LIFE, TC-SOS on real phones, pilot, accessibility, OTA rollback drill |

## 11. Evidence log

Record results in `app/docs/EVIDENCE.md` (app) and the subsystem notes (Pi/models): command, environment, date, count, caveat. EVIDENCE today covers 2026-11-20 on a container with no phone or Pi; the old "55/55 tests, 6 suites" figure is stale (51 test files now).
