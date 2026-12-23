---
title: Eating Model Log
date: 2026-12-22
tags: [distraction, eating, log]
status: active
---

# Eating model | log

[[Eating Model Brief 2026-12]] · [[Eating Model Research 2026-12]] · [[Eating Model Plan 2026-12]] · [[Distraction Subsystem]]

Newest at the bottom. Code: worktree `.claude/worktrees/phone-eating-model-f4db1f`, folder `models/distraction/experiments/eating/`. Data: `D:/rtdms-data/eating-2026-12/`.

## 22 Dec 2026

**Ideas and research.** 14 ideas written before reading any past result. Three Sonnet workers researched datasets, methods, and risk, products and small models. The key ablation was checked against the paper's own table.

**History.** Read the fair evaluation, the old package evidence and the overnight report, then looked at eating clips from training drivers.

- In SynDD an eating label is mostly one bite at the start, then chewing with both hands on the wheel. Old models were trained on all of it as eating.
- SynDD labels are 1 to 29 s long, so some are too short to be right.
- The full Drive&Act infrared mirror videos are on disk, though the brief and the fair evaluation say no infrared eating data exists. Food is visible in many of them.

**Split sealed** with a fixed seed before any modelling: 14 SynDD drivers and Drive&Act vp5, vp11, vp13. See `splits.json`.

**Plan written.** Chosen: a bite detector that looks only while a hand is at the mouth, using motion plus a small hand picture. Backup: motion only.

**Slip, fixed.** The hardware video encoder was the bottleneck for the 10 fps cache, so it was restarted on the CPU.

**User instruction (22 Dec, night).** Keep planning and building without asking, stop at a satisfying result. Still not done without a clear yes: connecting to the Pi, committing, and letting eating raise an alert.

**Checked by looking (training drivers only).** The body tracker follows the hands well in both sets. In most SynDD spans the bite is visible: pinched fingers at the lips, then the hand leaves. A few labels are wrong (one "eating" clip shows a hand on the temple).

**Fix.** The face mesh found a face in only 38 % of SynDD frames because it ran on the whole cabin. On a crop around the driver it found one in every frame of two videos where it had found 10 % and 0 %.

**Probe 1, first run (measured).** A hand-at-mouth moment exists in 87 of 88 SynDD spans and 75 of 76 Drive&Act spans. The trigger alone fires about 400 times per hour in this footage, mostly phone calls and hands on the head, so it only selects moments and proves nothing by itself.

**Tracker tests.** A worker wrote 81 unit tests against the written behaviour and found four real bugs (invalid tracker points counted as hands, mirrored scenes differing when no hand is visible, a bad face height, one sample copied before the history starts). All fixed before any training, 81 of 81 pass.

**Probe 1, final (measured).** With the face mesh on a driver crop the face is found in 93 % of SynDD frames (38 % before) and 77 % of Drive&Act. A hand-at-mouth moment exists in 88 of 88 SynDD spans and 75 of 76 Drive&Act spans. Passed.

**Probe 2, blind check (measured, 60 strips, one AI viewer that saw no labels).** Bites were told apart with 85 % balanced accuracy: 93 % on SynDD, 77 % on Drive&Act. Most Drive&Act misses were unwrapping food in the lap, which that set also labels as eating. Passed. **So the old conclusion that eating cannot be seen from this camera view is wrong for SynDD.** An AI viewer, not a person, did this check.

**Probe 3, first round (measured, 5 folds by driver, one seed).** Thresholds chosen on the same out-of-fold scores, so slightly optimistic.

| Variant | SynDD caught at about 5/h (88 events, 11.7 h) | Drive&Act caught at about 5/h (62 events, 8.4 h) |
|---|---|---|
| Motion only, no pictures | **60 of 88 (68 %)** at 4.8 | 37 of 62 (60 %) at 4.5 |
| Pictures only | 21 of 88 (24 %) at 5.0 | 35 of 62 (56 %) at 4.8 |
| Both | 51 of 88 (58 %) at 4.6 | 39 of 62 (63 %) at 5.0 |
| Average of the three | 61 of 88 (69 %) at 4.8 | 39 of 62 (63 %) at 4.3 |

Passed the 60 % bar, below the 85 % target. The movement-only model already beats every earlier attempt in ratio of catches to false alarms, on other drivers. The picture branch is weak although a viewer reads the same pictures well, so its training is the next thing to fix.

**Seen in the false alarms.** Several are real moments the dataset did not label, such as drinking or wiping the nose between two labelled actions. Labels used for scoring stay as they are.

**22 Dec, round 2 (measured, same folds and rule).** Two changes: Drive&Act windows where the hand never came near the mouth (unwrapping food in the lap) are left out of training, and a large video network pretrained on Kinetics-400 (R(2+1)D-18, official PyTorch weights, no sign-up) reads the pictures.

| Variant | SynDD at about 5/h | SynDD at about 2/h | Drive&Act at about 5/h | Drive&Act at about 2/h |
|---|---|---|---|---|
| Motion only, 5 seeds | 63 of 88 (72 %) | 52 of 88 (59 %) | 44 of 62 (71 %) | 35 of 62 (56 %) |
| Large video network | 69 of 88 (78 %) | 54 of 88 (61 %) | 57 of 62 (92 %) | 57 of 62 (92 %) |
| Average of both | **74 of 88 (84 %)** | 66 of 88 (75 %) | **56 of 62 (90 %)** | 52 of 62 (84 %) |

The large network is far too heavy for the Pi. It becomes the teacher for a small one (X3D-S, 2.1 M weights, also Kinetics-pretrained, from the PyTorchVideo model zoo).

**Export trap found.** OpenCV 4.14 gives wrong numbers for 3D convolutions and for averages over the batch axis, without any error. OpenCV 5.1 is right. NCNN is right but 20 times slower. The student is therefore exported with 2D layers only, and was checked equal to PyTorch on both OpenCV versions (largest difference 0.0000001). The runtime will check a stored reference answer when it loads.

**22 Dec, small student (measured, 5 folds by driver).** X3D-S learned from the labels and the teacher. Averaged half and half with the movement model it equals the teacher. With a threshold per dataset at up to 5/h: 77 of 88 on SynDD (88 %, 4.8/h) and 57 of 62 on Drive&Act (92 %, 4.3/h). **Stricter and more honest, one shared threshold chosen without the tested drivers: 71 of 88 (81 %) at 3.7/h and 57 of 62 (92 %) at 5.4/h.** At half the pose rate (5 per second, slower than the Pi's 6.7) the result is the same: 72 of 88 at 3.7/h and 58 of 62 at 5.6/h.

**Old ten SynDD test drivers (measured, comparison only, never used for training or tuning here).** The shipped files caught 19 of 20 at 1.5 false alarms per hour (4 in 2.6 h of whole videos). The best earlier attempt had 13 of 19 at 9.43/h. That table counted only alerts inside labelled clips (0.95 h); 2 of the 4 fall inside one, about 2.1/h by its denominator. The older rule also counts a flag that is still on when the next clip starts, so the two are close but not identical.

**FROZEN 22 Dec 2026 11:08, before the sealed drivers were scored.** Threshold 0.456, half movement and half pictures, flag held 20 s. Main result: windows at 10 poses per second, SynDD and Drive&Act apart. Second: 5 per second. No change to the model or threshold after this. First 12 digits of the SHA-256:

- `a489768c752b` *models/eating_v1/bite_motion.npz
- `e4a0498c485f` *models/eating_v1/bite_video.onnx
- `38a3e727c454` *models/eating_v1/check.npz
- `16705438c0ac` *models/eating_v1/eating_params.json
- `2a61ed61a673` *src/rtdms_distraction/eating.py
- `48d967ffaaba` *src/rtdms_distraction/eating_model.py
- `2e82424a8a92` *experiments/eating/score.py
- `dc83c61a1216` *experiments/eating/report.py

**SEALED TEST, 22 Dec 2026, run once after the freeze (measured with the shipped files in OpenCV 5.1).**

| Set | Caught | 95 % range | False alarms per hour | 95 % range | F1 | Median delay |
|---|---|---|---|---|---|---|
| SynDD, 14 drivers, 28 videos, 3.6 h | **25 of 28 (89 %)** | 73 to 96 % | **1.7** (6 alarms) | 0.6 to 3.6 | **0.85** | 1.7 s |
| Drive&Act, 3 drivers, 6 videos, 2.0 h | **15 of 18 (83 %)** | 61 to 94 % | **4.0** (8 alarms) | 1.7 to 7.9 | 0.73 | 2.5 s |
| SynDD at 5 poses per second | 25 of 28 | 73 to 96 % | 1.9 | 0.8 to 4.0 | 0.83 | 1.8 s |
| Drive&Act at 5 poses per second | 14 of 18 (78 %) | 55 to 91 % | 3.0 | 1.1 to 6.5 | 0.74 | 2.9 s |

Against the targets (85 %, F1 0.85, 5 per hour): SynDD meets all three as a point value. Drive&Act meets only the false-alarm target. The ranges are wide, so neither result proves the target for every driver. These drivers are now used up: any later version needs new ones for a fresh test.

**Live code (measured on the laptop).** The live class gave the same flag starts as the offline test on 4 comparison videos. The real `stream.py --held --eating` on a 45 s clip reported the bite at 16.4 s, as expected, raised no alert, and ran at the same frame rate as without the flag. Work on the camera thread: about 1 ms. A verdict: about 45 to 100 ms on one laptop thread. 290 distraction tests pass, 103 of them new.

**Not done or not known**

- Nothing ran on the Pi. A guess of 0.2 to 0.4 s per verdict there is judged, not measured.
- No test with the project's own fisheye camera; both datasets are only similar views.
- The drinking and phone veto was tested in code, not measured on data. The numbers above are without it.
- Drivers in SynDD act eating on request. Real meals may look different.
- The picture network starts from Kinetics-400 weights, downloaded after the user said to go on without asking for permission.

**Next:** when the Pi is available, measure verdict time, temperature and face frame rate with `--eating` on. Then decide whether fusion may use `meal`.

## Why bites are missed, and attempts to improve (22 Dec 2026, in progress)

Every miss on the development drivers was sorted by cause and looked at: 23 misses out of 150 events. The 6 misses of the sealed test were looked at too, so **those drivers can never again serve as a fresh test**.

| Cause | Seen in |
|---|---|
| The flag was already on when the labelled span began. Not a real miss | 4 of 23 development misses |
| Very quick bite: hand at the mouth for about half a second, so two or three blurred pictures at 5 per second | The most common cause, judged by eye |
| Jumping picture: the crop zooms or shifts when the face mesh drops out | Several, for example 39367, 93491, 63764 |
| Slow bite: movement model says resting hand (0.03), picture model sees food (0.83), the average lands just under the threshold | About half of the near-misses show the two models disagreeing, in either direction |
| No bite visible in the labelled span, or the hand was never seen at the mouth | A few |

**How variants are compared** (`experiments/eating/compare.py`): mean recall over seven false-alarm budgets from 1 to 8 per hour, one threshold for both datasets, five folds by driver, and a 90 % range for the change from resampling drivers. Current model: 0.827.

| Tried (measured) | Mean | Change, 90 % range | Decision |
|---|---|---|---|
| Average the two scores as log-odds | 0.834 | 0.000 to +0.018 | Too small |
| Take the higher score | 0.769 | -0.101 to -0.001 | Worse |
| Learned combination of all class scores | 0.843 | -0.017 to +0.043 | Not clear |
| The same plus context (time near the mouth and so on) | 0.783 | -0.080 to +0.019 | Not better |
| Movement model taught by the large network | 0.811 | -0.041 to 0.000 | Worse |
| Movement model with one face size per window | 0.825 | -0.010 to +0.015 | No change |
| Both, and both with varied speed | 0.812, 0.825 | -0.034 to +0.003, -0.027 to +0.008 | No gain |

| Picture model on steady clips (`steady.py`: one box per window, varied timing and speed) | 0.819 | -0.036 to +0.014 | No gain |
| Old and steady picture models together | 0.829 | -0.015 to +0.018 | No gain, and twice the work on the Pi |

**Conclusion, 22 Dec 2026: the shipped model stays unchanged** (its file hashes still match the frozen ones). At 5 false alarms per hour the combinations and retrained models gave 77 to 85 % on SynDD (now 80 %) and 92 to 97 % on Drive&Act (now 92 %). The highest values come from the learned combination, whose range still includes no change.

**A bigger network alone does not solve it (measured):** with the large teacher in place of the small one, 13 of the 18 missed SynDD events are still missed (15 in all). The likely limits (judged) are the few examples (150 events from 57 development drivers) and quick bites that show food for only two or three pictures. **What could move it:** more labelled bites, above all from the project's own camera, and a faster picture rate around the hand contact, which was not tried.
