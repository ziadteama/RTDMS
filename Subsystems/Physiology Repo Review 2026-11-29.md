---
title: "Physiology Repo Review — 10 public HR/HRV repos checked against our Garmin path (29 Nov 2026)"
tags:
  - subsystem
  - physiology
  - research
aliases:
  - HR repo review
status: done
updated: 2026-11-29
code_path: models/physiology
---

# Physiology Repo Review (29 Nov 2026)

↑ [[Home]] | [[Physiology Subsystem]] | context: [[Physiology New Approach]] | follow-up:
[[HR Forecast Experiment 2026-11-29]]

The user brought a list of 10 public repos about HR/HRV fatigue, stress, illness and arrhythmia.
Four Sonnet agents read each repo's code (via `gh`, nothing cloned or run) and judged it against
our real input: the **Garmin FR265 Connect IQ app** sends 1 Hz integer HR, a worn flag, 1 s wrist
motion, `watch_ms` and 0–4 RR per packet. **There is no raw PPG waveform**: Garmin's
`Toybox.Sensor` API offers only HR and beat intervals.

## Verdict

**No repo has code to adopt.** Three give small ideas, one gives test data. None shows that HR
predicts drowsiness better than drive time.

| Repo | Verdict | Why |
|---|---|---|
| InomedisInc/early-drowsiness-detection | Skip | Shipped results are 100 % (label leakage). Split by sample, not subject, plus SMOTE. Its "drowsy" label is built partly from HR. The paper itself gives AUC 0.573 for the RR-derivative features. "5–8 min early" has no false-alarm control. Uses 500 Hz seat ECG; data not released |
| ajinkyachintawar/ironinsight | Skip | The 2 Hz HRV comes from a mock adapter; gym fatigue, not driving |
| ayen-123/Real-Time-Driver-Drowsiness… (Pi + Xiaomi band) | Skip | Fixed HR thresholds with no reasoning, no quality gate, no RR. Our Garmin path is further along |
| peasypi/Stress-Detection-From-Wearables | Skip | Its results come from skin conductance (EDA), skin temperature and the 64 Hz PPG waveform, not HR. This likely explains our WESAD 0.545. No license |
| StanfordBioinformatics/wearable-infection | **Borrow idea** | Median baseline, count only HR taken while still, require two windows in a row before alerting. Its per-person baseline across days fits a phone-side trip view, not the Pi |
| Welltory/hrv-covid19 | **Borrow data** (CC0) | Real RR streams from ~185 users: an optional test set for the RR-coverage gate and RMSSD/pNN50. No driving context |
| zdzdliu/PPGArrhythmiaDetection | Skip | A real paper (JAHA 2022), but needs 100 Hz clinical PPG. PyTorch, no license, no weights |
| VivaanGupta17/cardio-ai | **Borrow idea** | Looks AI-generated (2 days of commits, no tests, simulated benchmark, 12-lead ECG). Idea: a reading must stay bad for N s, plus a cooldown and hysteresis, before it can act |
| obss/BIOBSS | Skip | Pins old numpy/scipy, plus matplotlib and neurokit2; dormant since 2023. Fills no gap |
| PGomes92/pyhrv | Skip | Pulls in biosppy and matplotlib at import time; no ectopic-beat correction. Fills no gap |

The toolkit agent also checked our own RR path (`garmin_hrv.py`). It already filters bad beats,
never computes successive differences across a gap, and refuses HRV below 0.8 coverage. Missing
pieces such as ectopic correction, Lomb-Scargle and DFA don't matter for 60 s wrist windows.

**Better reference:** NeuroKit2 (MIT) as a **test-only** cross-check of our RMSSD/SDNN/pNN50.
Don't copy code from `hrv-analysis`, because it is GPL-3.0.

**AF / irregular-rhythm flag:** don't build it. The published methods are validated on ECG RR,
and our sparse wrist RR while driving would give false positives. It would also be a medical
claim, and we are a driver-assistance tool.

## Found in our own code while checking

`fusion/src/dms_fusion/emergency.py` (`_window_s`) has two gaps:

- **One sample can shorten the SOS wait.** It checks only the latest HR. A single reading below 40
  or above 150 marked good quality, while the driver is already in WAITING, cuts the wait from
  10 s to 5 s. The fix is the persistence and cooldown idea above.
- **"No pulse while worn" is not implemented.** [[Physiology New Approach]] (D24) lists it, but the
  code checks only the 40/150 bounds.

Both are open; see [[Open Items and Next Steps]].
