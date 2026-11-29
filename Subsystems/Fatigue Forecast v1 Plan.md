---
title: "Fatigue Forecast v1 — plan for a model that warns before drowsiness (29 Nov 2026)"
tags:
  - subsystem
  - fusion
  - physiology
  - face
  - plan
aliases:
  - forecast v1
  - fatigue forecast
status: proposed
updated: 2026-11-29
---

# Fatigue Forecast v1 Plan

↑ [[Home]] | evidence: [[HR Forecast Experiment 2026-11-29]] · [[Physiology Decision Log]] |
roles today: [[Physiology New Approach]] | camera: [[Face Subsystem]]

**Status: proposed, parked until the supervisor agrees.** The evidence is verified: HR and HRV
can't forecast alone and add nothing to time on MPD-DF. Sources: a read-only Codex design consultation (29 Nov, `gpt-6.2-sol`, high
effort), two Sonnet research agents, and discussion with the user.

## Goal

Warn the driver **before** drowsiness starts, for example "take a break in about 15 min". This
is not the alarm for eyes that are already closing; that stays with fusion and the camera.

## Design rules (decided with the user, 29 Nov)

- **The Garmin is a proof-of-concept sensor, not the product.** Nothing may depend on
  Garmin-only data or Garmin's ecosystem: no Body Battery, no Garmin stress score, no sleep-score
  complication, no Garmin Connect sync, no Garmin Health API. Physiology inputs are only what any
  HR wearable gives: 1 Hz HR, RR intervals when available (quality depends on the sensor, so the
  coverage gate stays), and wrist motion.
- **HR and HRV must earn their place.** They are separate switches, **off by default**. Each is
  turned on only if a paired test shows it adds value (see Evaluation).
- Existing invariants hold:
  - fusion owns alerts, and physiology alone never beeps;
  - missing or bad input contributes nothing, never a guess;
  - numpy/scipy only on the Pi, and the physiology path stays under 1 % of one core;
  - no heart data stored on the Pi.

## Model

A **regularised discrete-time landmark hazard model**.

- Every **30 s** it estimates the chance that the **first sustained drowsiness onset** happens in
  the next **5, 10 and 15 min**.
- It fits one-minute hazards on a flexible baseline of elapsed drive time. At each forecast the
  observed features are frozen and the time baseline advances. The minute-by-minute survival
  probabilities are multiplied, so the three horizons are coherent.
- It uses drives with no event as censored follow-up, rather than throwing them away.
- Reference for the method: Tanner et al. 2020, dynamic survival prediction with landmarking
  (LSHTM).

| Input | Source | Default |
|---|---|---|
| Elapsed drive time, flexible | Pi clock | on |
| Time of day (circadian) | Phone time | on |
| **Sleep last night, hours awake** | **Sahi check-in before the drive**: "hours slept?" and "when did you wake?". Optionally auto-filled from Android Health Connect (vendor-neutral; Samsung, Fitbit, Oura, Garmin and others write to it) | on |
| Trends over the last 1–5 min in blink duration, blink rate, EAR and PERCLOS | `models/face` on the Pi | on |
| HR deviation from the driver's baseline, HR slope | Any wearable, through `HrStream` | **off**, behind a switch |
| PRV / HRV (RMSSD, SDNN) at ≥ 80 % RR coverage and enough adjacent pairs | Any wearable, through `garmin_hrv` | **off**, behind a switch |

**Output:** timestamped risks for 5, 10 and 15 min, plus a flag for which inputs were available.
These go to fusion and the app. Fusion decides whether to show a gentle break prompt. It is
never the buzzer.

**Privacy:** sleep answers and any Health Connect data stay on the phone. The Pi receives only
the readiness numbers (sleep hours, hours awake).

## Where HR and HRV could still help, ranked (Codex)

| # | Idea | What would confirm it |
|---|---|---|
| 1 | **Pre-drive readiness:** 5 min of seated resting HR, overnight resting HR where available | Improves onset prediction beyond sleep, hours awake and time of day |
| 2 | **Personal baseline across several rested drives**, instead of the first 5 min. Four MPD-DF drivers (S04, S09, S13, S22) were already tired at the start | A paired gain over the first-5-min normalisation |
| 3 | **In-drive hazard modifier:** HR deviation, HR slope and usable PRV on top of clock + camera + readiness | Earlier warnings at equal false alarms per hour |
| 4 | **Sleep debt × HR:** one interaction, fixed in advance | A held-out gain over both main effects, in rested vs sleep-restricted drives |
| 5 | **HR reaction after an alert or prompt** | Randomised prompts vs sham prompts; predicts recovery beyond the pre-prompt state |
| 6 | **Respiration** | First agrees with a respiration belt during driving, then adds forecast value |

**Verified evidence (29 Nov, [[HR Forecast Experiment 2026-11-29]]):**

- On MPD-DF, HR and HRV add nothing to time within drivers.
- Across drivers (pooled, secondary), boosted-tree HR + time beats boosted-tree time:
  - h5: +0.05, with the CI including 0;
  - h10: +0.05, with the CI including 0;
  - h15: +0.085, with the CI above 0.
- The h15 gain disappears against the logistic clock model (0.622), and recall at 5 % FAR
  doesn't improve.

So HR's best remaining chance is ranking drivers (ideas 1–2 above), and it has to be tested on our
own multi-drive data.

## Evaluation that an examiner should accept

- **The comparison the clock can't win by construction:** at equal elapsed-time landmarks, rank
  held-out drivers by who reaches onset sooner, among comparable pairs still at risk.
- **Arms:** flexible clock; clock + readiness; camera + readiness + clock; each plus HR and/or PRV
  (paired).
- **Primary operating point:** the share of onsets warned **2–10 min early** at **≤ 0.5 false
  warning episodes per hour**. Thresholds and cooldown are fixed on validation data before
  testing.
- **Also reported:** missed onsets, lead time, calibration at 5/10/15 min, and censoring-aware
  Brier scores. Scored on continuous replay that includes event-free drives and sensor dropout.
- Whole drivers are held out, personalisation is tested chronologically, and bootstraps
  resample by driver.
- **Physiology is enabled only if** its paired improvement clears zero without hurting
  calibration.

## Data we must collect (Codex protocol, to become a one-page protocol)

1. Pilot: **20 drivers × 4–6 drives**. Two rested baseline sessions, plus counterbalanced sleep
   and time-of-day conditions in the simulator.
2. **Before each drive:** a sleep diary, hours awake, caffeine, pre-drive sleepiness (KSS), and
   5 seated minutes of HR/RR.
3. **During the drive:** wearable packets, a chest ECG reference, the camera and drive events,
   all time-synced. A respiration belt on a subset.
4. Consented research storage, off the Pi.
5. **Labels:** blinded raters mark sustained onset from simulator EEG/EOG, with KSS every 5 min
   as corroboration. Onset uncertainty and censoring are kept.
6. Deliberate sleep restriction and randomised prompts happen **in the simulator only**.
7. A supervised naturalistic road validation runs the model **in shadow**, with independent
   observer ratings and stop rules.

Fairness and ethics follow [[4.3 Ethics]]: consent, age, gender and eyewear spread, and the
ability to stop at any time.

## Build order

1. ~~Verified verdict~~ done 29 Nov: both pass rules fail. Then supervisor agreement (30 Nov).
2. A pre-drive check-in in Sahi (2 questions); readiness numbers to the Pi over the existing link.
   This needs a contract CR.
3. Hazard model v1 trained on MPD-DF with clock + time of day. Readiness and camera terms are
   added as our own sessions arrive (MPD-DF has neither sleep data nor public face video).
4. Runs in shadow in fusion, logged next to decisions, before any prompt is shown.
5. The data-collection protocol, then the sessions, then the full evaluation above.
