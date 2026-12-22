# RTDMS | Fresh mirror experiments

**Decision: keep live texting disabled.** Drive&Act remains the primary geometry source. SynDD supplements it with explicit texting sides. Both cheap classifier controls failed. The spatial model has only synthetic checks. No existing training assets were reused.

## Evidence

Numbers in the following tables are local laptop measurements from this run. The original data sources are [Drive&Act](https://driveandact.com/) and [AI City 2024 Track 3](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/). No new recordings. No test split scoring. No Pi measurements. Training used the laptop GPU. Replay used the CPU.

| Drive&Act center mirror | Result |
|---|---|
| Complete archive CRC check | Passed. 30 videos, 29 with midlevel activity labels. Excluded the unlabeled video. |
| Official split 0 | 19 train, 4 validation, 6 test videos. Respectively 56, 15 and 19 phone-interaction groups. |
| Image control | 16,717 training samples, including 903 positive. 3,593 validation frames, including 171 positive. |
| Epoch 5 | 54 positive frames detected, 177 negative frames flagged. |
| Epoch 15 | 1 positive frame detected, 8 negative frames flagged. |
| Supervision | 4,625 candidate training review frames, 847 validation. No verified phone boxes or contact labels yet. |

The control saw full letterboxed frames. It predicted broad phone interaction. Its behavior varied considerably across epochs. These results cannot establish texting clip recall.

| SynDD rear-view pilot | Result |
|---|---|
| Original A1 mirror MP4s | 138. New driver groups 47 train, 10 validation, 10 sealed test, 2 quarantined. |
| Label exclusions | 71 ambiguous or unmatched rows and 1 invalid interval. |
| New lower-cabin crops | 35,418 train and 7,674 validation. Overlap exclusions at 2 Hz were 214 and 242 sample times, respectively. |
| After trimming interval edges | 32,461 train crops, 5,342 positive. 7,048 validation crops, 1,012 positive. |
| Epoch 5 validation | 58 true positive, 954 missed, 162 false positive, 5,874 true negative frames. |
| FP32 ONNX parity | 168 inputs. Largest absolute score difference 0.00000304. Basic graph optimization. |
| Fusion replay at 10 Hz | 312 independent validation intervals. Excluded 8 overlapping intervals. 3 hits among 39 texting intervals, 7.69% clip recall. Right 3/20, left 0/19. |
| False alarms | 13 in 0.88 negative hours, 14.77/h. 9 during passenger conversation, 3 singing or dancing, 1 control panel. |
| Latency | Median 3.15 s, p95 7.25 s across the 3 hits. None within 1 s. |
| Driver bootstrap | Approximate 95% interval for recall 0–15.79% and false alarms/h 1.23–34.43. Only 10 validation drivers. |

Replay used the actual fusion decision, with no actuators. It assumed a valid face and available spatial support, and counted independent, annotated segments only. One 245-second label overlapped several activities. The crop pilot excludes conflicting ticks. Replay excluded entire conflicting events. Long suspect labels need adjudication before further training. Do not compare these numbers to an on-road alarm rate. The two datasets have different labels and protocols.

## Reproduction and next gate

The main vault lives under C:/Users/youss/projects/RTDMS. Its linked Git worktree is C:/Users/youss/projects/RTDMS-texting on phone/texting-ir at base 0fa0d3a. Code is saved locally and uncommitted. No branch switch in the original checkout. No live path was edited.

[Runbook](file:///C:/Users/youss/projects/RTDMS-texting/models/distraction/docs/TEXTING_CLEAN.md) includes setup and commands. Use the isolated module root. Private data and run artifacts are in D:/rtdms-data/texting-ir-clean. Drive&Act checkpoint continuation used --epochs 15. SynDD parity, checkpoint hashes, event counts and per-driver results are in syndd/control. The new NCNN Python binary was blocked by Windows Application Control. The allowed ONNX Runtime export passed comparison after switching both validation and replay to basic graph optimization.

Local checks passed for all 19 new tests and Ruff. The distraction suite returned 177 passes and 4 existing failures in test_demo_fixes.py. The old test double supplies None where hybrid.py checks the crop size. Existing code and tests were preserved.

**Next** Review the primary Drive&Act training frames locally. Record actual phone boxes and contacting hands, explicit absence and unknowns. The review tool starts from original existing public data and saves numeric labels only. No webcam needed. Review validation separately. Do not let interval-level phone activity labels stand in for visible contact. Supervised spatial training, calibrated temporal scoring, complete production integration, concurrent Pi checks and authorized target validation remain open. No Pi accuracy tests or live activation are authorized.
