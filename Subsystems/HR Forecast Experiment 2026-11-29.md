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

## Can we fill the gaps, rebuild ECG, or improve the Garmin app? (research, 29 Nov)

Two Sonnet research agents. Sources are those they cited; several items are marked "snippet
only" because some pages could not be fetched.

**Gap-filling the beats.** It doesn't add information.
- Imputers rebuild missing beats from the neighbouring beats plus a prior. Beat-to-beat
  variation is exactly what can't be recovered, and imputation biases RMSSD and pNN50 low.
- Time-domain HRV survives about 35 % scattered loss (Davis-Wilson et al., snippet). Our bursty
  gaps are the hard case.
- No validated AI imputer exists for wrist RR.
- Correct practice is what `garmin_hrv.py` already does: successive differences only between
  real neighbouring beats, plus a coverage gate.
- **Ceiling test:** tonight's clean-ECG HRV arm is the best any perfect gap-filler could reach.

**HR → ECG.** Not possible.
- CardioGAN, P2E-WGAN and similar models need the raw PPG waveform, about 128 Hz
  (arXiv 2010.00104).
- Many RR series map to the same 1 Hz smoothed HR, so any generated ECG is invented.

**The wider field.**
- No 2022–2026 study shows a wrist signal adding to time on task when it is controlled for and
  evaluated subject-wise.
- No public dataset combines a wrist wearable, drowsiness labels and driving.
- **PPG-DaLiA** (UCI, CC BY 4.0): wrist BVP at 64 Hz plus chest ECG, 15 subjects. The best bench
  to measure our HRV error under bursty ~50 % beat loss.

**Garmin app limits.**
- **Mostly the device's cap.** The optical sensor emits beat intervals only when its own
  signal-quality check passes. Garmin's developer forum has an acknowledged, unfixed bug about
  `heartBeatIntervals` gaps on Forerunner, Fenix and Venu models. Our app already uses the right
  API (`heartBeatIntervals`, `:period 1`, 25 Hz accelerometer), and `:period` changes batching only.
- **Not available:** last night's measured sleep (no API; `UserProfile` sleep times are
  configured, not measured), HRV status, and raw PPG. Raw PPG would need the enterprise Garmin
  Health SDK, which is licensed and unlikely for us.
- **Available:** `SensorHistory` stress / Body Battery (with `has` checks; forum bugs reported)
  and `ActivityMonitor` `respirationRate` / `stressScore`.
- **Enhancements, in order:**
  1. **Polar H10 straight to the Pi**: BLE 0x180D, about USD 90–100. Near-complete RR.
  2. Per-second coverage logging: idle vs driving vs strap.
  3. Try `ActivityRecording` and `:period 4`.
  4. Stress, Body Battery and respiration in the packet once a minute.
  5. A "seconds without RR" counter in the packet.

  Buy the strap only if the clean-ECG HRV arm beats time-only.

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
