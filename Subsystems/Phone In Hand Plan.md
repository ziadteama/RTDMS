---
title: Phone In Hand Plan
date: 2026-12-21
tags: [distraction, phone, texting, plan]
status: active
---

# Phone in hand | research and plan

[[Texting Handoff]] · [[RTDMS Phone In Hand - Worker Handoff]] · [[Texting Model Transfer]] · [[Texting Body Pose]] · [[Distraction Subsystem]] · [[Open Items and Next Steps]]

> [!summary]
> Our detector is reasonable. The weak parts are the alert timing (0.39 s against an industry norm of 2–5 s), the stand-in labels (action intervals, not "phone in hand"), and the false-start metric (scripted other actions, not real driving). Fix timing first on cached scores, then get possession labels from public IR data, then compare a detector-plus-rules pipeline against a multi-task classifier at a fixed false-alert budget.

## User decisions | 2026-12-21

- **No new recordings** on the target camera. Public data only.
- **Industry timing.** Alert about 2–5 s after holding starts, and within 1 s of that condition being met.
- **Held phone only.** A phone resting in the lap or on a mount is negative even if the driver glances at it.
- Standing rules still hold: single driver, either hand, calls and passive holding count; skeleton is supporting evidence, never a required wrist or finger gate; fusion owns alerts; invalid input gives false/null; face model keeps ≥15 fps on the Pi; consumed SynDD test stays locked.

## What deployed systems do (web research, accessed 2026-12-21)

| Source | What it shows |
|---|---|
| Euro NCAP 2026 Driver Engagement v1.2, SD-201, SD-202 | Phone use is judged through repeated glances: 10 s cumulative within 30 s; warning within ±2 s of that; 60% true positives on scripted trials and 0.05 false alerts per hour on naturalistic driving; monitoring may start after 1 min at ≥10 km/h |
| Motive, Samsara (VTTI and vendor studies) | Phone held ≥5 s and speed above about 25 mph; Samsara also requires an active trip |
| Nauto (VTTI) | Escalating alerts at 2.5, 4 and 5.5 s |
| Seeing Machines | 4 s single glance away; accumulated glance rule as in Euro NCAP |
| Netradyne patent US20250381975 | Crop around the wrist, phone classifier, accumulate over N frames, gaze from keypoint deviation, phone raised into windscreen view |
| arXiv 2512.22298 (Pi 5 CPU) | INT8 at about 16 FPS, NIR at night, look-alike negative classes, temporal head: on at 0.75 for about 1 s, off at 0.60 after 3 frames |
| Drive&Act domain shift | Colour→IR drops to 24.7%, cross-view 27.5%; DMD shows IR is fine when trained in-domain |

Takeaways: every deployed system waits seconds, gates on speed, uses look-alike negatives, and treats gaze or head-down as supporting evidence. None alerts on a sub-second hold.

## What is wrong with our approach

1. **Timing.** Dwell 0.39 s and a reset on every invalid face tick. Industry uses 2–5 s with tolerance.
2. **Labels.** SynDD call/texting action intervals stand in for "phone in hand". They cannot prove possession or score resting/mounted phones.
3. **Metric.** False starts are counted on scripted other actions (0.784 h), not on normal driving, so per-hour rates are not comparable with 0.05/h.
4. **Gaze unused.** Head pitch and "face lost right after head down" are not evidence yet.
5. **Face-invalid mask** may hide texting frames (head down). Needs an audit.
6. **Repeated tuning** on the same 20 development videos. Treat all of it as development, not validation.

## Plan

### Step 1 | Timing replay on cached scores (running)
No training. Replay [[Texting Model Transfer]] caches with 1/2/3/5 s sliding windows, start/release hysteresis and two invalid-tick policies (reset, hold). Audit the face-invalid mask. Pre-registered choice: most hits with ≤10 false starts per hour. Control to reproduce: 39/80 hits, 30 false starts, 38.27/h, median 0.8 s. Output `syndd-wide/timing-v1/`. Results go in [[Phone In Hand Timing]].

Done, see [[Phone In Hand Timing]]: 2 s window gives 41/80 and 8 false starts vs 39/80 and 30.

### Step 1b | Follow-ups from step 1 (running 2026-12-21)
- **Alert cooldown:** a new onset within 3/5/10 s of the last alert continues the same episode. Removes repeat alerts caused by face dropouts without breaking "invalid input gives false". Output `timing-v2/`.
- **Driver-split check:** choose the rule on 5 drivers, test on the other 5, both ways. Shows whether the timing gain survives new drivers before we trust it.
- **Head pitch cache:** run the existing face model on the 20 development videos at the same 5 Hz ticks, then test "head down toward hands" as supporting evidence. Output `head-v1/`. Stops after a one-video pilot if the full run would take over 3 hours.
- **Public data inventory** for step 3 labels. Output `inventory-v1/`.

### Step 3 inventory result | 2026-12-21
`D:/rtdms-data/texting-ir-clean/syndd-wide/inventory-v1/inventory.json` (13 datasets, read-only scan).
- **No held / resting / mounted phone labels exist anywhere locally, and no phone boxes on IR frames.** The YOLO phone boxes are RGB web data. These labels must be made.
- Closest existing pieces: Drive&Act inner mirror (IR, 12 subjects, phone sub-actions: interacting 84, reaching for 49, placing 53, retracting 50), `action_v1/data/phone_lap` (hand vs lap crops), `direct-v1` held-phone pairs (RGB, 205 held phones), 3MDAD IR cups and bottles (look-alike negatives).
- Label order: 1) Drive&Act inner mirror, 2) SynDD rear view train/val drivers only, 3) 3MDAD IR for look-alikes only.
- Gaps: DMD, AUC, State Farm, V-COCO, RISEF not on disk; licences unstated for SynDD, Drive&Act, 3MDAD (fine for research use, check before any release).
- Cooldown tested and dropped (see [[Phone In Hand Timing]]).

### Step 3a | Drive&Act label proposals (running 2026-12-21)
User chose **auto-propose, then AI agent review** (public Drive&Act images only). About 800 proposals at 1 Hz, balanced over the 12 subjects, classes held_phone / resting_phone / lookalike_held / no_phone / unclear, proposed from the release detector plus Drive&Act phone sub-action intervals. Reviewers look at 12-tile contact sheets. Output `D:/rtdms-data/texting-ir-clean/labels-v1/`. Splits by subject.
- Proposals done: 792 over 12 subjects (66 each), 68 sheets. Proposed: held 237, resting 319, look-alike 16, no phone 53, unclear 167. Script `scripts/texting_label_propose.py` and `texting_label_sheets.py`, 5 tests.
- **Detector caveat:** at score 0.15 the release detector fires on the centre-console panel in almost every frame, so most "resting" proposals are false. Reviewers label from the image and ignore boxes. Worth a hard-negative fix in the detector later.
- Review done: four AI reviewers, all 792 frames covered, `labels-v1/review/R1–R4.csv`. Overlap agreement 43/48 (90%); every disagreement involved "unclear". Merged to `labels-v1/labels.csv` (disagreement → unclear): **held phone 287** (82 high, 188 medium, 17 low confidence), **no phone 233, other object held 187, unclear 85, resting phone 0**. Spot-check of one held sheet by Cursor agreed.
- Labels track Drive&Act intervals without the reviewers seeing them: phone-interacting frames → held 272/290; other-object intervals → look-alike 178/206; non-phone → no phone 175/206.
- **Gap:** Drive&Act shows no phone resting in view, so resting/mounted negatives must come from elsewhere (SynDD non-phone stretches, `action_v1/data/phone_lap`).
- **Current models on these labels (no training)**, held phone 287 vs other object or no phone 420, AUC with 95% CI over subjects (recomputed by Cursor from `labels-v1/eval/scores.csv`):

| Score | AUC | Recall at 10% false positives |
|---|---|---:|
| Release detector, all boxes | 0.49 [0.40, 0.56] | 0.04 |
| Release detector, console boxes removed | 0.69 [0.61, 0.76] | 0.44 |
| `direct-v1` held-object model | 0.69 [0.62, 0.75] | 0.40 |

  The console false box puts the raw detector at chance. Even without it, neither model separates a held phone from a held newspaper or cup well. Worst subjects 9, 12, 3. Console zone (472, 852, 593, 986) in 1280×1024 px. Script `scripts/texting_label_eval.py`, 4 tests.
- **Whole-driver-region classifier (Motive style)**, YOLO26n-cls from local ImageNet weights (`D:/rtdms-data/action_v1/src/yolo26n-cls.pt`), grey 224 px, leave-2-subjects-out 6-fold CV, out-of-fold scores in `labels-v1/cv-v1/oof.csv`. Scripts `texting_held_cv.py`, `texting_held_cv_export.py`, 3 tests. 1.53 M params, 0.4 GFLOPs, 30.7 ms/frame on one laptop CPU thread (FP32 ONNX, not measured on the Pi).

| Score | AUC [95% CI by subject] | Recall at 10% false positives |
|---|---|---:|
| Detector, console removed | 0.69 [0.61, 0.76] | 0.44 |
| Classifier 224 px | 0.75 [0.70, 0.81] | 0.39 |
| Classifier 160 px | 0.69 [0.64, 0.75] | 0.24 |
| **Equal rank average of classifier 224 + detector** | **0.83** (first computed as 0.79 [0.76, 0.84] with untied ranks; see correction below) | — |

  The rank average has no fitted weights (computed by Cursor from the two out-of-fold files). The classifier and the detector see different things, so the two-model pipeline (plan option A plus B together) is the direction. Still far from 0.9+; with about 8 training subjects per fold, data is the limit. Worst subjects 15, 6, 7. Caveats: frames within a video are correlated; AI-reviewed labels.
### Step 3b | SynDD train-driver labels (2026-12-21)
799 frames from 47 SynDD rear-view train drivers (17 each), script `scripts/texting_label_syndd.py` (4 tests), output `D:/rtdms-data/texting-ir-clean/labels-v2-syndd/`. Val and test videos never opened. Four AI reviewers (R5–R8), all frames covered, overlap agreement 36/48 (75%); every disagreement was no phone vs unclear, none involved a held phone. Merged `labels.csv`: **held phone 173, no phone 491, other object 30, unclear 105, resting 0.** No recurring false box like the Drive&Act console.

> [!important] SynDD "texting" intervals often show no phone
> Of 150 frames inside SynDD texting intervals (classes 5, 6), only 44 show a held phone; 56 show none and 49 are unclear. Cursor checked 4 of the "no phone" frames: hands on the wheel, no phone in view. Calls (classes 2, 3) are clean: 127/131 held. So the action labels overstate texting, which explains much of the low texting recall in the event replays (14/40). Train and score on reviewed possession labels, not intervals.

- Resting phones are still missing in both sources. Next candidate: `action_v1/data/phone_lap` crops, or targeted search in SynDD unannotated stretches.
- **Combined CV (`labels-v2-syndd/cv-v2/`, script `texting_held_cv2.py`, 5 tests).** Same YOLO26n-cls recipe, 6 folds holding out 2 Drive&Act + about 8 SynDD subjects each.

| Eval set | Score | AUC [95% CI] | Recall at 10% FP |
|---|---|---|---:|
| Drive&Act | classifier | 0.76 [0.70, 0.81] | 0.38 |
| Drive&Act | detector, console removed | 0.69 [0.61, 0.76] | 0.44 |
| Drive&Act | **rank average** | **0.85 [0.82, 0.89]** | **0.60** |
| SynDD train drivers | classifier | 0.69 [0.63, 0.74] | 0.18 |
| SynDD train drivers | detector | ~~0.99~~ invalid | — |

> [!warning] Detector numbers on SynDD train drivers are not valid
> `det_v2d` was trained on SynDD infrared mirror video of these same 49 train drivers (model card in `models/distraction/models/README.md`), and the frames were selected with it. Its 0.99 there is a training-set score. Drive&Act was never in its training, so the Drive&Act rows are clean.

> [!note] Correction to the Drive&Act-only rank average
> Recomputed with tie-averaged ranks (79% of detector scores are 0): 0.83, not 0.79. With the combined-trained classifier, 0.85.

- **Classifiers do not transfer between camera setups:** trained on Drive&Act only → 0.51 on SynDD; SynDD only → 0.59 on Drive&Act. Mixing gives no measurable gain on either. Our car camera is a third setup, so any score here is only a proxy for it.
### Step 3c | Blind SynDD val labels (2026-12-21)
600 frames from the 10 SynDD val drivers (never in detector or classifier training), sampled at fixed times without the detector, tiles with no boxes, shuffled sheets. Script `scripts/texting_label_syndd_val.py` (4 tests), output `D:/rtdms-data/texting-ir-clean/labels-v3-syndd-val/`. Reviewers R9–R12, all frames covered, overlap agreement 42/48 (88%); no held vs no-phone disagreement. Merged `labels.csv`: **held 167, no phone 321, other object 12, resting 1, unclear 99.**
- Blind labels confirm the texting finding: in texting intervals (classes 5, 6) only 49/130 frames show a held phone; calls 109/110.
- **Blind val result** (`labels-v3-syndd-val/eval/`, script `texting_held_val.py`, 3 tests; recomputed by Cursor). 167 held vs 334 not held, CI over 10 drivers:

| Score | AUC [95% CI] | Recall at 10% FP | Call recall | Texting recall |
|---|---|---:|---:|---:|
| **Release detector `det_v2d`** | **0.96 [0.93, 0.98]** | **0.90** | 0.96 | 0.92 |
| Whole-region classifier (all labels, 8 epochs) | 0.63 [0.58, 0.70] | 0.20 | 0.28 | 0.08 |
| Rank average | 0.91 [0.87, 0.95] | 0.72 | 0.77 | 0.73 |

  Shipped threshold 0.40: **recall 0.84 at 2.1% false positives.** Versus look-alikes only (n = 12): detector 0.90.

> [!important] What this changes
> 1. **The detector already finds a visible held phone well in its own camera setup**, texting included (0.92 at 10% FP). The old "texting fails" result came mostly from action labels that mark texting when no phone is in view, plus the 0.39 s timing.
> 2. **The whole-region classifier does not generalise** (0.63 on new drivers, 0.08 texting recall). Drop it. Its Drive&Act gain came from the detector failing there, not from the classifier being good.
> 3. **The real risk is camera domain.** Same detector: 0.96 on SynDD's view, 0.69 on Drive&Act's. Our car camera is a third view. Accuracy there is unknown until something from that camera is checked.
> Caveats: these 10 drivers set the detector's thresholds; negatives are mostly easy no-phone frames; AI-reviewed labels.

### Detector variants on another camera view (`det-variants-v1/`, script `texting_det_variants.py`, 4 tests)
- Fisheye-trained `det_v2h_fish` is **not** better than `det_v2d` on Drive&Act (console out: 0.55 vs 0.58) or SynDD val (0.89 vs 0.89), both run as `.pt`.
- **Caution:** `det_v2d` gives different scores as `.pt` (ultralytics) and as ONNX (repo loader): SynDD val 0.89 vs 0.96, Drive&Act console out 0.58 vs 0.75. The `.pt` path probably preprocesses differently; trust the ONNX numbers and treat the fisheye comparison as unproven. NCNN is blocked by Windows Application Control on this laptop, so the INT8 and NCNN builds were not tested.
- Drive&Act with console out scored 0.75 here vs 0.69 in `labels-v1/eval` (zone rule applied to every box ≥ 0.05 here, only the top box there).
- Earlier plan line: label SynDD rear-view train-split drivers the same way (closest view to our mirror camera, likely has resting phones). Keep SynDD val drivers for the end-to-end event replay; test stays locked.

### Suggestions not yet started
- **Episode-level scoring:** grade one alert per hold episode, like Euro NCAP trials, instead of per tick onsets.
- **Two-stage alert:** quiet wrist vibration at about 2 s, buzzer at 4–5 s (Nauto escalates the same way). Lets a short rule run without nagging.
- **Speed gate from CARLA:** no phone alert below about 10 km/h or in the first minute of a trip (Euro NCAP allows both). Fusion already gets `vehicle` input on `fusion/vehicle-signal`.
- **Clip-level look-alike negatives:** mine the cups, food and bottles that cause the 8 remaining false starts and add them as hard negatives in step 3.

### Step 2 | Pi concurrent baseline
Fix power and reboot, fix the camera mount, then measure CPU, fps and temperature with face + distraction + pose running together.

### Step 3 | Possession labels and two candidate models
Label held / resting / mounted / look-alike on public IR data (Drive&Act inner mirror first, SynDD rear view, 3MDAD IR). Train:
- **A. Detector plus rules:** YOLO26n at 320 px INT8 about 5 Hz on the driver region, a held/resting/look-alike check on its boxes (`direct-v1`), zones from face landmarks (ear, chest/lap, raised into windscreen), head pitch and optional skeleton as evidence.
- **B. Multi-task classifier (Motive style):** shared backbone with heads for phone visible, held vs resting, zone and look-alike, plus pose and head-pitch inputs.

Choose at a fixed false-start budget on held-out public drivers.

### Step 4 | Fusion rule and end to end
Phone rule plus speed gate in `fusion/`. Run end to end in CARLA with the real Pi.

### Step 5 | Validation and loose ends
Held-out public drivers; live spot-check tally with nothing stored; false alerts per hour from CARLA drives (timestamps and scores only). Then merge `fusion/vehicle-signal` and `sim/carla-sim`, BLE pairing, SOS end to end.
