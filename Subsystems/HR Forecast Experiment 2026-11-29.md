---
title: "HR Forecast Experiment — can Garmin heart rate forecast fatigue? (29 Nov 2026)"
tags:
  - subsystem
  - physiology
  - experiment
  - mpd-df
aliases:
  - HR forecast test
  - last fair test
status: running
updated: 2026-11-29
code_path: models/physiology/tools/forecast
---

# HR Forecast Experiment (29 Nov 2026)

↑ [[Home]] | [[Physiology Decision Log]] | [[Physiology New Approach]] | before this:
[[Physiology Repo Review 2026-11-29]] | process: [[Orchestration Playbook]]

## Why

Goal from the user: **a model that warns of fatigue before it happens.** The 20 Nov MPD-DF run
([[Physiology Decision Log]]) tested only *detection now*, with simple features and models, on
clean chest ECG. HR scored 0.761 and time into the drive 0.824; HR on top of time added +0.006
(CI includes 0). Three things were never tested:

1. **Forecasting:** predict drowsiness 5, 10 or 15 min ahead, not "drowsy now".
2. **HR with the time trend removed:** does HR say anything the clock doesn't?
3. **Sequence models:** a small CNN or GRU on the raw HR curve instead of hand-made features.

This is the last fair test. Either HR earns a role as a forecasting input, or the report gets a
defended negative result.

## Rules fixed before any result

- **Input is Garmin-like, not ECG.** MPD-DF ECG → R-peaks → beat HR smoothed over N beats
  (N = 5 and N = 10, because Garmin doesn't document its smoothing) → 1 Hz → integer bpm. RR is
  dropped in bursts (~50 % of packets empty, as in the first real watch session). Features go
  through the Pi's own `HrStream`. Clean-ECG numbers are reported only as an upper bound.
- **Target:** on windows where the driver is **awake now** (label 0), does label ≥ 2 start within
  the next h minutes (h = 5, 10, 15)? Windows that are already drowsy are excluded.
- **Scoring:** leave-one-subject-out, mean within-subject AUROC, paired subject bootstrap
  (5,000 draws, seed 42) of model − time-only, recall at 5 % false alarms, warning lead time.
  Every arm has a control with labels shuffled within each subject, which must score ≈ 0.5.
- **Pass rules:**
  - *HR alone can do it:* HR-only beats time-only, with the 95 % CI of the difference above 0.
  - *HR adds value:* HR + time beats time-only, with the CI above 0.
- Every arm is reported, failures included. The target is not changed after seeing results.
- **Secondary (added during the run, not a pass rule):** the pooled across-driver AUROC and lead
  time. In a monotonous simulator drive, fatigue rises with time, so within-driver AUROC
  naturally favours the clock (time-only median 1.0). The pooled view asks whether HR helps tell
  *which* drivers get tired early.

## Arms

| Arm | Script | What |
|---|---|---|
| E1 Forecast | `tools/forecast/e1_forecast.py` | Logistic and HistGradientBoosting on HR-only / time-only / HR + time; HR slopes over 5/15/30 min and HR SD |
| E2 Detrended | `tools/forecast/e2_detrend.py` | HR-vs-time curve fitted **inside each training fold**, subtracted from the held-out driver; residual, and residual + time |
| E3 Sequence | `tools/forecast/e3_sequence.py` | 1D CNN and GRU (≤ 50k params) on the last 15 min of 1 Hz HR, with and without time; 10 subject-grouped folds, 3 seeds, CPU |

Shared harness: `tools/forecast/harness.py` (tests in `test_harness.py`), with Garmin-like
streams from `tools/forecast/garmin_like.py`. Branch `physio/hr-forecast`.

## How it was run

- **MAIN (Opus)** wrote the plan and pass rules, briefed one **Sonnet orchestrator** in a git
  worktree, and re-verifies the results.
- The orchestrator wrote briefs with `faithful-brief` and dispatched **Codex** through
  `codex-delegate` to write all the code. It used `gpt-reserve` at medium effort, and
  `gpt-6.2-sol` for the leakage-critical harness only, to save quota.
- **agy** stayed a read-only reviewer.
- Data: MPD-DF raw ECG and annotations from figshare `10.6084/m9.figshare.28455737` (CC BY 4.0),
  100 files with md5 verified, stored in `/home/teama/data/mpddf/`. Venv `~/.venvs/mpddf`.
- **Reproduction gate passed:** the rebuilt windows give 66,454 windows and 47,504 eligible, with
  HR 0.761022 and time 0.824221. That matches [[Physiology Decision Log]] / `docs/MPDDF.md` §9 to
  every printed digit.

Problems on the way (details in [[Dev Environment and Test Devices]]):

- **Codex sandbox blocked:** Ubuntu 24.04 restricts user namespaces, so `bwrap` failed. Fixed
  with an AppArmor profile for `/usr/bin/bwrap`. Preflight: `bwrap --unshare-net --ro-bind / /
  true`.
- **agy:** headless writes need `--dangerously-skip-permissions` (not approved), and
  `--remote-agent` doesn't support `-p`. So the GPU probe was inconclusive and everything ran on
  CPU (16 cores). The dataset is small, so a GPU wasn't needed.
- **Doubled output path:** results first landed in
  `models/physiology/models/physiology/results/forecast/`; fixed in the scripts.
- **`np.exp` overflow** in the sequence-model sigmoid; replaced with `scipy.special.expit`.

## Results

> [!warning] Pending verification
> Filled in after the orchestrator's re-run and MAIN's check. Unverified numbers are not
> recorded here.

## Decision

Pending. See the pass rules above. What follows in each case:

- **Pass:** HR becomes a shadow input to the forecast model.
- **Fail:** the forecast model is built on time on task, time of day, pre-drive readiness and
  camera blink/PERCLOS trends, with HR as a minor input.

## Room for improvement (discussed with the user, 29 Nov)

The room is in **new signals**, not more HR modelling:

1. **Early camera signs:** blink duration, blink rate, PERCLOS slope, yawns, head nods. `models/face`
   already computes most of them. Needs our own labelled sessions. **Large** expected gain.
2. **Pre-drive readiness:** sleep, hours awake, time of day. Needs a Garmin sleep/Body Battery API
   check, or 3 questions in the app. **Large** gain across drivers.
3. **Steering activity from the watch accelerometer:** drowsy drivers make fewer small
   corrections. Needs a change to D24, which says motion is "quality only, never a fatigue
   feature", plus labels. **Medium** gain.
4. **Personal models across several drives:** about 92 % personal vs about 61 % across people in
   the literature. Needs repeated drives. **Medium** gain, later.
5. **A "minutes until drowsy" survival model:** a calibrated "break in ~15 min". **Small** gain,
   better for the app.

The shared bottleneck is **our own labelled data**: 10–20 drivers, with camera, watch and phone
together, and a self-rated sleepiness score (KSS) every 5 minutes.
