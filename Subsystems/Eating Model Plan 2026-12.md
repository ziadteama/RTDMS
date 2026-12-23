---
title: Eating Model Plan 2026-12
date: 2026-12-22
tags: [distraction, eating, plan]
status: built, waiting for a Pi test
---

# Eating model | implementation plan

[[Eating Model Brief 2026-12]] · [[Eating Model Research 2026-12]] · [[Eating Model Log]] · [[Distraction Subsystem]] · [[Pi Runtime]]

> [!success] Outcome, 22 Dec 2026
> All probes passed and the model is built, behind `--eating`, off by default and never an alert. On drivers sealed until the end it caught **25 of 28** eating events at **1.7** false alarms per hour (SynDD) and **15 of 18** at **4.0** (Drive&Act). Details in [[Eating Model Log]].
>
> **Two differences from this plan.** The picture model is larger: 45 to 100 ms per verdict on one laptop thread instead of the 10 ms goal. It therefore runs on its own thread, and its Pi cost is still unknown. And a pretrained video network, first as a teacher and then as the small student, replaced the picture-by-picture network, which was too weak.

> [!important] In one paragraph
> The old attempts learned from the wrong moments. In the training videos an "eating" label is usually **one bite, then 10 to 15 s of chewing with both hands on the wheel**, so most "eating" frames show normal driving. The plan is to detect the **bite itself**: a short sequence that starts when a hand reaches the mouth. The model sees how the hand and mouth move and a small picture of the hand. Repeated bites then confirm a meal.

## 1. Why earlier attempts failed

Checked in the files and by looking at the footage on 22 Dec 2026.

| Attempt | Result (source: fair evaluation, SynDD test) | Why it failed |
|---|---|---|
| Food boxes | 0 of 19 | Food is hidden by the fingers at the moment of the bite |
| 3 hand-to-mouth moves in 20 s plus chewing | 1 of 20 | The clips hold one bite. The rule could not fire |
| Frame classifier v2 to v6 | 14 of 19 at 104.77 false alarms/h, down to 1 of 19 at 3.14 | Every frame of the span was labelled eating, so chewing with hands on the wheel taught "normal driving is eating" |
| v5 and v6 on Drive&Act | 0 of 40 clips | 42 training clips of 3 s from 8 drivers. The full videos were not used |
| Temporal model B | 0 of 19 | Same label problem; its inputs were food and phone boxes |
| GRU at hand-at-mouth | **13 of 19 at 9.43/h** | The only one that looked at the right moment. Lost to yawning behind a hand, because it never saw the mouth open |

**Shared cause (judged): labels and moment, more than the network.** The best old result is the only one that worked on the bite. A second cause is measurement: 19 clips give a range of about ±20 points, so versions were chosen on noise.

> [!note] Two claims in the brief are out of date
> "No true infrared eating data on disk" is no longer right. The full Drive&Act centre-mirror infrared videos are in `D:/rtdms-data/texting-ir-clean/driveact`: 76 eating events from 12 drivers unpacked, and 34 more from 3 drivers in the zip. In them food is often clearly visible.

## 2. What counts as eating

- **Bite:** a hand brings food to the mouth and leaves again. This is what the model scores.
- **Eating flag:** on after a confident bite, held while more bites follow, off 20 s after the last one.
- **Meal (for a stricter fusion rule):** two bites within 60 s.
- **Must not trigger it:** yawning (also behind a hand), talking, singing, hand on face or head, scratching, drinking, phone at the ear, reaching. Smoking cannot be tested: no footage on disk.
- **Severity:** low. The crash studies support a mild warning, not an alarm.

## 3. Ideas compared

| Idea | Expected benefit | Data exists? | Pi cost | Effort | What would kill it |
|---|---|---|---|---|---|
| **A. Bite sequence: hand and mouth motion plus a hand crop, only while a hand is at the mouth** | High | Yes | Small, triggered | Medium | Recall under 50 % at 5/h in cross-validation |
| B. Motion only, no pictures | Medium | Yes | Almost none | Low | Cannot separate a bite from a hand on the face |
| C. Chewing rhythm alone | Low | Yes | None | Low | Talking looks the same |
| D. Mouth opens before the hand (as an input to A and B) | Medium, unproven | Yes | None | Low | No gain when added |
| E. Video network on every frame | Medium | Yes | High, constant | High | Pi budget |
| F. Food detector | None shown | No visible food in SynDD | One more detector | High | Already failed twice |
| G. Whole-span frame classifier (the old path) | None shown | Yes | Constant | Done | Already failed |
| H. "Hand at mouth" without naming the cause | Easy recall, many alarms | Yes | None | Low | False alarms per hour |
| I. Watch motion | Good for meals | Not in cars | None on the Pi | High | Watch on the other arm |
| J. Large model as labeller, synthetic food | Unclear | Needs downloads | None | Medium | Human check needed anyway |

**Chosen: A, with D inside it. Backup: B. Fallback output: H as an information-only flag.**
Rejected: C alone, E, F and G for the reasons above; I and J are later options.

## 4. Data

| Set | Use | Amount | Licence |
|---|---|---|---|
| SynDD A1 rear view, 45 drivers | Training and 5-fold cross-validation | about 90 eating spans, about 12.7 h | Research, by request |
| Drive&Act inner mirror, 12 drivers | Training and cross-validation | 76 eating events, about 8 h | Research only |
| **SynDD, 14 sealed drivers** | **Final test, used once** | about 28 spans, about 4 h | as above |
| **Drive&Act vp5, vp11, vp13** | **Final test, used once** | 34 events | as above |
| SynDD test, 10 drivers | Comparison with the old table only. Not fresh proof | 19 clips | as above |

- The final drivers were drawn with a fixed seed before any modelling (`D:/rtdms-data/eating-2026-12/splits.json`). Older models trained on some of them; this one does not. Clips of the three Drive&Act drivers were scored by the old v4 to v6 models.
- Splits are always by driver. Labels: inside an eating span only the hand-at-mouth moments count as bites. Chewing time is ignored in training, neither eating nor normal.
- Weights trained on these sets are for academic use only.

## 5. Evaluation, fixed before training

- **Caught:** an eating flag starts between 1 s before and 3 s after the labelled span. Drive&Act events less than 10 s apart are one event.
- **False alarm:** any flag start outside that window. Counted over **all** remaining time, not only labelled clips. Food preparation and entering or leaving the car are left out.
- **Report:** recall with a 95 % range, false alarms per hour with a 95 % range, F1, median delay, clip and hour counts, and which activities cause false alarms. SynDD and Drive&Act are reported separately, never only pooled.
- **Targets:** recall at least 85 %, F1 at least 0.85, at most 5 false alarms per hour, aiming for 2.
- SynDD is a stress test: 15 staged distractions in 8 minutes. Ordinary driving has far fewer.
- Thresholds come from cross-validation on the development drivers. The final set is opened once, after everything is frozen.

## 6. Probes and stop rules

| Probe | Question | Pass | Otherwise |
|---|---|---|---|
| 1. Trigger | Does pose see a hand at the mouth in eating spans? | At least 90 % of spans | No hand-based method can reach 85 %. Widen the trigger once, then report the ceiling |
| 2. Eye check | Can a careful viewer tell bites from other hand-to-mouth moments, not knowing the label? | At least 80 % balanced accuracy | The view does not hold the information. Lower the target |
| 3. Learnability | Motion only, picture only, both; same folds | At least 60 % caught at 5/h | Under 50 %: stop, use the backup or H, and say so |

## 7. Pi budget

Body pose (6.7 per second) and the face mesh already run for the drinking check. The motion part adds arithmetic only. The crop network runs only while a hand is at the mouth. Goal: under 10 ms per run on one Pi thread, no change to the 15 fps face floor. **Only a Pi measurement can confirm this, and the Pi is off limits until the user says so.**

It joins the drinking check: the cup model keeps its job, a cup vetoes eating, and a phone call vetoes both.

## 8. Work packages

| WP | What | Files | Needs | Done when |
|---|---|---|---|---|
| 1 | 10 fps video cache, pose and mesh signals | `models/distraction/experiments/eating/` | - | Every development video has signals |
| 2 | Hand-at-mouth episodes and probe 1 | same | 1 | Table with recall ceiling |
| 3 | Probe 2, blind check | same | 2 | Accuracy with range |
| 4 | Training and probe 3 | same | 2 | Cross-validated table, three variants |
| 5 | Freeze, export to ONNX, one final test | `models/distraction/models/eating_v1/` | 4 | Final table |
| 6 | Runtime module, `--eating` flag, off by default | `src/rtdms_distraction/eating.py`, `scripts/stream.py`, tests | 5 | Tests pass, same output as training code |
| 7 | Notes, log, model card | `Subsystems/`, `models/README.md` | 6 | Written |

Branch: `phone/eating-bite` (zone `phone/`, as for earlier distraction work). Fusion and `pi/` are other zones and stay unchanged: the flag is reported in the status only and raises no alert until the user agrees.

## 9. Open points for the user

- A Kinetics-pretrained video network might help. It needs a download, so it is asked for only if probe 3 falls short.
- About 10 people eating in front of the real camera would settle what public footage cannot.
