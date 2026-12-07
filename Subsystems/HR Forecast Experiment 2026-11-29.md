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
status: done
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

## Code audit by Codex (read-only, 29 Nov)

Found while the arms were running. Items 1–3 are being fixed and re-run (package W7) before the
final table:

1. **E3 could read the clock.** Its padding mask revealed elapsed time before minute 15
   (`e3_sequence.py:26`), and its default 10-fold split differed from the time-only comparator's
   folds. Fix: full 15-min windows only, the same folds as E1, and a re-run at h = 5/10/15 with
   1 seed plus the shuffled control. The old E3 JSONs are superseded.
2. **Warning thresholds used test labels.** The recall @ 5 % FAR threshold came from the held-out
   negatives (`metrics.py:66`), and lead time credited the earliest crossing without replaying
   alert episodes. Fix: thresholds from training-fold out-of-fold predictions. AUROC is unaffected.
3. **RR look-ahead of up to 1 s.** Beats grouped by `floor(time)` were available at the start of
   that second (`hrv_features.py:23`). Fix: stamp each batch at its closing boundary.
4. **Optimistic eligibility, not fixed.** "Awake now" uses the true label, and E1's complete-case
   filter drops early and HR-poor windows (`harness.py:38`, `e1_forecast.py:49`). Documented as a
   limitation, with the rows removed reported per arm. The synthetic feed also assumes perfect
   contact and no wrist motion.

Issues 1 and 2 inflate results, so fixing them cannot make HR look worse than the early numbers
suggested.

**Arms added during the run (labelled as such):**

- E1-HRV: RR-based RMSSD, SDNN and pNN50 plus 10-min trends, through the Pi's `garmin_hrv` with
  the 0.8 coverage gate. HRV-only, HRV + time and HR + HRV + time. Includes a clean-ECG RR upper
  bound, which is the ceiling any gap-filler could reach. Added because the user asked whether
  HRV helps.
- Secondary pooled across-driver view (see Rules).

## Run log (29 Nov)

| Time | Event |
|---|---|
| 18:51 | Orchestrator: MPD-DF downloaded (md5 verified), windows rebuilt, W1 gate passed (§9 reproduced exactly). Codex was blocked by the bwrap sandbox at this point |
| ~18:58 | The user installed the AppArmor profile for `bwrap`; Codex verified in `workspace-write` |
| 19:02 | `248b75b`: Garmin-like HR/RR streams; `mpddf_score --windows` required |
| 19:11 | `e1958fa`: forecasting harness, written by `gpt-6.2-sol` |
| 19:16 | `f6bc970` E1/E2 and `3b30f42` E3 committed; first runs started |
| ~19:50 | Doubled output path found |
| ~20:06 | Codex read-only audit and design consultation: 4 issues |
| 20:10 | `ee09592`: E1-HRV arm, secondary pooled analysis, output-dir fix, stable sigmoid (`expit`) |
| 20:14 | `c50dee2`: audit fixes (E3 time leak and shared folds, thresholds from training subjects, RR boundary) |
| 20:15 | **Re-runs on the fixed code**: E1, E2, E1-HRV and secondary in one job; E3 with 1 seed in another |
| ~22:00 | Last secondary run done; orchestrator final report and `32a5a18` (summaries + `TABLE.md`) |
| 22:20 | MAIN verification (36 tests, N10 E1 byte-identical); final PDF built |

**First runs vs re-runs.** The re-runs fix the E3 time leak and the shared folds, set
thresholds from training data only, and stamp RR at the end of each second. They also add the
HRV arm (Garmin-like and clean-ECG) and the pooled view. Numbers from the first runs are kept
out of this note. The preliminary figures in the supervisor report are labelled as such.

**Supervisor report** (for the meeting with Dr. Emad, 30 Nov):

- **Final, verified:** `~/Documents/RTDMS - Can Heart Rate Predict Driver Fatigue (final).pdf`,
  5 pages, A4, built locally from HTML with headless Chrome.
  - Source in the vault: `Subsystems/attachments/HR Forecast supervisor report 2026-11-30.html`.
  - Rebuild with `google-chrome --headless=new --no-pdf-header-footer --print-to-pdf=<out> file://<html>`.
- **Earlier draft, preliminary numbers:** the Claude Doc
  <https://claude.ai/artifact/5ZWe3CXZd7W2Ubci7K3yY2> and its 6-page PDF. It belongs to the
  user's other Claude account and could not be edited after the account switch. Its numbers
  match the verified E1 values, but it lacks the HRV and pooled results.

## Results (verified 29 Nov, 22:20)

Full table: `models/physiology/results/forecast/TABLE.md` on branch `physio/hr-forecast` (commit
`32a5a18`). Within-subject mean AUROC, leave-one-subject-out, Garmin-like input, N = 5 smoothing
unless stated otherwise. N = 10 and clean ECG give the same conclusions.

| Arm | 5 min | 10 min | 15 min |
|---|---|---|---|
| HR only (logistic) | 0.574 | 0.497 | 0.451 |
| Time only (logistic) | 0.825 | 0.812 | 0.808 |
| HR + time (logistic) | 0.824 (−0.001, CI −0.042..+0.065) | 0.786 (−0.026) | 0.789 (−0.019) |
| HR + time (boosted trees) vs time (boosted trees) | 0.860 vs 0.829 (+0.031, CI −0.022..+0.095) | 0.782 vs 0.755 (+0.028, CI incl. 0) | 0.692 vs 0.721 (−0.028) |
| E2: HR residual (time trend removed) | 0.48–0.52 | | |
| E2: residual + time vs time | −0.001 to −0.007 (CI below 0) | | |
| E3: CNN/GRU on HR (leak fixed, 1 seed) | alone 0.41–0.52; best with time `cnn_time` h5 −0.047 (CI −0.116..+0.027) | | |
| E1-HRV, Garmin-like | only 260–291 of ~20,000 windows (~1.5 %) pass the 0.8 coverage gate; HRV alone 0.51; HRV + time ≈ time | | |
| E1-HRV, clean ECG (h5 only; h10/h15 parked by the user) | HRV alone 0.51–0.54; HRV + time 0.77–0.79 vs time 0.81–0.83 | | |
| Shuffled-label controls | 0.44–0.54 on every arm | | |

**Secondary (pooled across drivers, not a pass rule):**
- HR-only pooled AUROC is 0.40–0.57.
- Boosted-tree HR + time vs boosted-tree time:
  - h5: +0.052 (CI −0.044..+0.147)
  - h10: +0.050 (CI −0.028..+0.130)
  - h15: +0.085 (CI +0.022..+0.144 at N5; +0.019..+0.148 at N10)
- The h15 gain only appears because the boosted-tree time model is weak there (0.54). The
  logistic time model scores 0.622 pooled, which leaves HR + time with about +0.00.
- Recall at 5 % FAR doesn't improve (h15: 0.287 → 0.249), and no multiplicity correction was
  applied. Treat it as a lead, not a result.

**Verification:**
- The orchestrator reproduced the W1 gate exactly, got byte-identical JSONs for `e1_n5_h10` and
  `e2_n5_h5`, and found an empty diff for `src/`, `pi/`, `fusion/`, `app/` and `contracts/`.
- MAIN re-ran the forecast test suite (**36 passed**) and fully re-ran `e1_forecast.py` at N = 10.
  All three horizon JSONs were **byte-identical**.
- Not verified: an E3 seed reproduction (single run), and the runtime Docker `verify` (Docker is
  not installed on this machine; `src/` is unchanged).

## Decision (29 Nov)

**Both pass rules fail.**

- HR can't forecast fatigue alone (HR-only is far below time-only, CI entirely below 0).
- HR doesn't add value to time (every HR + time CI includes 0 or is below it).
- The same holds for the detrended HR and sequence models.
- HRV is almost never computable from the wrist sensor, and doesn't help even with perfect ECG
  beats.

As planned, the forecast model leads with time on task, time of day, readiness from the sleep
check-in, and camera trends. HR and HRV are off-by-default switches. See
[[Fatigue Forecast v1 Plan]].

- **Chest strap (Polar H10): parked** by the user ("we are never getting one"). The h5 clean-ECG
  HRV result already shows perfect beats wouldn't help.
- **Open lead for our own data:** the h15 pooled hint, personal multi-drive baselines, and
  pre-drive resting HR.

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

## Readiness inputs without Garmin lock-in (research + user decision, 29 Nov)

- **The user's decision:** the Garmin is a proof-of-concept sensor, not the product, so no Garmin-only
  data goes into the design. The full rule is in [[Fatigue Forecast v1 Plan]].
- **Sleep and crash risk:** the AAA Foundation study (Tefft 2016, 7,234 drivers) found that
  4–5 h of sleep in the prior 24 h means about 4.3× the crash risk of 7 h or more. Under 4 h
  gives about 15× the odds of crash responsibility (a separate SLEEP-journal study). Both figures
  come from press and search summaries; check them against the papers before citing.
- **The watch can't read measured sleep.** Connect IQ has no sleep-duration API. A sleep-score
  complication exists only from API 6.0.2, and its FR265 support is unverified. This is Garmin-only
  anyway.
- **Android Health Connect is vendor-neutral.** Garmin writes sleep sessions to it, with stages
  from about Garmin Connect 5.14.1. Resting HR and HRV are unconfirmed, and Body Battery is never
  written. `react-native-health-connect` has an Expo config plugin, with our Kotlin module as the
  fallback. Use it only as an optional auto-fill.
- **Primary readiness input:** a 2-question check-in in Sahi before the drive (hours slept, wake
  time). It works with any wearable or none, and the data stays on the phone.
- **Garmin Health API:** business-only, and a student is unlikely to be approved. Skip.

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
