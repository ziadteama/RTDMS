# RTDMS | Center-mirror phone localization pilot

**Decision — keep live texting off.** The model can locate some visible handsets, but fails the driving alert criteria even with optimistic face availability. The best next investment is better spatial labels and training examples of visually similar activities. Keep the official test split sealed.

## What the experiment measured

All counts, rates and errors below are local laptop measurements or arithmetic from measured results. Sampling choices, operating thresholds and tolerances are experimental settings. The project targets are from the supplied brief. The [Drive&Act mirror data](https://driveandact.com/) label broad phone interaction. Reading, tapping and composing messages cannot be separated by this experiment.

The official validation partition contains only two drivers in four videos. They contributed 15 phone interactions and 0.963 hours of labeled negatives. We excluded 2,064 seconds without activity labels from exposure. State continued through these gaps. A hit required a new fusion texting onset inside the interaction. The replay used the original camera timestamps and no actuators. It assumed a valid face. The new location model supplied spatial evidence only. No learned temporal scorer, pose feature, call veto or real Pi scheduling was included.

| Validation result | Native mirror input | Half-size then upsampled |
|---|---:|---:|
| Interaction hits | 7/15 (46.7%) | 8/15 (53.3%) |
| Hit within one second of behavior onset | 4/15 | 5/15 |
| Median onset latency among hits | 0.75 s | 0.57 s |
| 95th percentile among hits | 4.94 s | 6.94 s |
| False onsets | 7 | 9 |
| False onsets per labeled negative hour | 7.27 | 9.35 |

The additional reduced-resolution hit was exactly on the event boundary after preceding evidence. The result does not establish that shrinking improves detection. The primary full-resolution run caught 4/7 for one driver and 3/8 for the other. Six of seven false alarms came from the first driver. False onsets involved placing objects twice and writing, calling, using a laptop, closing a bottle and eating once each. Five of the eight misses never reached the high threshold. Four misses lasted about one second or less.

## Threshold sensitivity

These are development diagnostics, not an independent test. Fixed half-second dwell, low threshold at 60% of high. The first operating point tested was 0.75. Lower thresholds can trigger before an event and reduce the count of new onsets inside it.

| High threshold | Full-size hits | False onsets | Reduced-size hits | False onsets |
|---|---:|---:|---:|---:|
| 0.25 | 7 | 335 | 7 | 338 |
| 0.50 | 8 | 144 | 8 | 132 |
| 0.75 | 7 | 7 | 8 | 9 |
| 0.90 | 1 | 0 | 2 | 0 |

The brief calls for at least 85% clip recall. No tested setting achieved it, even for the broader interaction label. Zero observed false onsets over this short exposure does not establish dependable operation.

## Training and checks

Astra inspected lower-cabin crops from approved public footage. The numeric annotations are approximate, not human-certified. Of 184 reviewed samples, 54 phone marks and 70 visible negatives were used for training, 14 marks and 16 negatives for validation, and 30 were left unknown. Contact means apparent hand adjacency. The pilot does not infer what a thumb did. No prior team crops, predictions or model weights were used.

A randomly initialized MobileNetV3-Small feature extractor trained for 25 epochs on the laptop GPU. The phone and contact heads share the same features. The initial inference model missed all training centers. A controlled check on the same subset recovered 10/11 after refreshing batch normalization with unaugmented training images. The calibrated model placed the strongest phone peak inside 53/54 provisional training boxes and 10/14 validation boxes. The contact peak was within 16 pixels of 12/14 approximate validation contact points. These sparse checks are not clip-level performance.

The FP32 ONNX model was 822,683 bytes. Maximum validation heatmap difference from full-precision CUDA inference was 0.00000154. Convolution quantization reduced the file to 369,517 bytes and retained 10/14 validation center hits but changed evidence by as much as 0.0871. The video replay used FP32. File size says nothing about Pi RAM or speed.

The replay regression test found NumPy booleans rejected by fusion's strict Python identity check. The new state machine now emits Python booleans. Both video summaries were recomputed from cached model outputs after this correction. The original uncorrected event summaries were discarded.

Refreshing training-only normalization also failed to rescue either earlier control. On SynDD validation, frame hits rose from 58 to 97 while false-positive frames rose from 162 to 398. On Drive&Act, epoch 5 went from 54 to 6 hits and epoch 15 from 1 to 2. Those checks did not replace the original checkpoints.

## Handoff

The isolated branch is phone/texting-ir in C:/Users/youss/projects/RTDMS-texting. No commits or live edits. The [runbook](file:///C:/Users/youss/projects/RTDMS-texting/models/distraction/docs/TEXTING_CLEAN.md) records the commands. Private draft marks, checkpoints, export hashes and traces remain under D:/rtdms-data/texting-ir-clean/driveact/pilot-roi. The official test footage was not scored.

All 23 focused tests passed. The distraction suite returned 181 passes and the same four pre-existing demo fixture failures. Ruff passed for the new Python files. Graphify's local AST index was updated. No target-camera measurements, new recordings or actual Pi results are claimed.

The next gate is independent human review of existing public frames. Confirm phone boxes, contact, hidden devices and idle holds. Include confusers on training drivers only. Add subject-disjoint out-of-fold sequences before fitting a temporal scorer. Keep the current validation results as development evidence. Real camera visibility and live alert validation remain blocked by the recording restriction.
