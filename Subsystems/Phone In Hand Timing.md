---
title: Phone In Hand Timing
date: 2026-12-21
tags: [distraction, phone, texting, results]
status: verified
---

# Phone in hand | timing replay results

[[Phone In Hand Plan]] · [[Texting Handoff]] · [[Texting Model Transfer]] · [[Texting Body Pose]]

> [!warning] Scope
> Development set only: 20 SynDD rear-view IR videos, 10 drivers, 80 call/texting action intervals, 0.78389 h of scripted other actions. Action labels are a stand-in for "phone in hand". Not independent, not possession truth.

> [!summary]
> Industry-style timing cuts false starts by about 4× with no loss of hits. A 2 s window needing 80% of valid ticks above 0.25 caught 41/80 events with 8 false starts (10.21/h), against the current rule's 39/80 and 30 (38.27/h). Timing does not lift the recall ceiling of about 50%. That ceiling is the detector and the labels, which is step 3 of the plan.

## Method

Script `models/distraction/scripts/texting_timing.py` (worktree `RTDMS-texting`, branch `phone/texting-ir`, uncommitted), tests `tests/test_texting_timing.py`. Outputs in `D:/rtdms-data/texting-ir-clean/syndd-wide/timing-v1/`: `grid.json`, `invalid-audit.json`.

- Replays the cached `grip-v1` phone scores at 5 Hz through `dms_fusion.decide`, counting fresh onsets as before.
- Sliding window of W ∈ {1, 2, 3, 5} s. On when the share of valid ticks with score ≥ high reaches f ∈ {0.6, 0.8} and at least half the window's ticks are valid; off below f/2. high ∈ {0.25, 0.4}.
- Untracked-face ticks: **reset** clears the window (as today); **hold** keeps it for up to 1 s. Both output false on the untracked tick itself.
- Choice rule fixed before running: most hits with ≤10 false starts/h, tie → lower median delay.

## Results (all 32 rows in `grid.json`)

| Rule | Hits /80 | Calls /40 | Texting /40 | False starts | Per hour | Median delay |
|---|---:|---:|---:|---:|---:|---:|
| Current: dwell 0.39 s, reset | 39 | 25 | 14 | 30 | 38.27 | 0.8 s |
| Reset, 2 s, 80%, 0.25 | 41 | 27 | 14 | 8 | 10.21 | 1.4 s |
| Hold, 5 s, 60%, 0.25 (rule winner) | 37 | 27 | 10 | 7 | 8.93 | 2.4 s |
| Hold, 2 s, 80%, 0.25 | 41 | 27 | 14 | 10 | 12.76 | 1.4 s |
| Reset, 2 s, 80%, 0.4 | 32 | 25 | 7 | 1 | 1.28 | 1.4 s |

- The pre-registered winner (5 s hold) loses 4 texting events. The 2 s reset row beats the current rule on every count but misses the 10/h cap by 0.21/h. Do not re-pick it on this set; carry both into held-out testing.
- Raising high to 0.4 nearly removes false starts but halves texting recall.
- Hold is slightly worse than reset here. In the replay an untracked tick drops the flag, so the next tracked tick can start a fresh alert. That inflates hold's false starts and may need a fusion-side hold instead.

## Face-untracked audit

- Untracked share of ticks: calls 14.9%, texting 10.6%, other actions 16.5%. Texting is not hidden by the face mask.
- Only 7.9% of ticks with score ≥ 0.25 are untracked (375 of 4,726).
- 8 of the 41 misses of the current rule are at least half untracked.
- No head pitch or face landmarks are cached for these videos; only validity masks and arm geometry. Head-pitch evidence needs a face pass first.

## Follow-up | cooldown and driver split (timing-v2)

Script `scripts/texting_timing_check.py`, outputs `timing-v2/cooldown.json` and `split.json`. Independent rerun byte-identical; 12 tests passed.

- **Cooldown does not help.** Merging an onset within C s of the last alert lowers hits in every row: reset 2 s goes from 41 hits / 8 false to 38 / 6 at C = 3 s. SynDD actions run back to back, so an alert that carries over from the previous action swallows the next event's onset. On a real drive this would be correct behaviour, so this is partly a metric artefact. Drop cooldown for now and revisit with episode-level scoring.
- **Driver split (choose on 5 drivers, test on the other 5):**

| Direction | Rule chosen | Test hits /40 | Test false/h | Current rule hits | Current false/h |
|---|---|---:|---:|---:|---:|
| A → B | reset 2 s, 80%, 0.25, C 3 s | 18 | 7.2 | 20 | 38.4 |
| B → A | hold 3 s, 60%, 0.25 | 18 | 21.8 | 19 | 38.1 |

- Reading: on unseen drivers, timing cuts false starts 1.7–5× for 1–2 fewer hits per 40. The 41/80 figure is optimistic; the 10/h budget does not reliably hold on new drivers. Timing alone is not enough; step 3 (possession labels, look-alike negatives) is still needed.

## Follow-up | head pitch as evidence (head-v1)

Script `scripts/texting_head_cache.py` ran the existing face model (same settings as the validity masks) on all 20 videos at the grip-v1 ticks, about 1 h on the laptop. Outputs `head-v1/val-{i}.npz` (pitch, yaw, face_ok). Face validity agrees with the old masks on 100% of 48,745 ticks; timestamps match exactly. 4 tests passed.

- Over all tracked ticks, head-down pitch is slightly higher for calls (7.1°) and texting (7.6°) than for everything else (3.5°).
- **But where it would matter, it points the wrong way.** On ticks where the phone score is already ≥ 0.25, true call/texting ticks have median pitch 8.0° (2,160 ticks), while the other actions that cause false starts have 13.4° (500 ticks). Pitch separates them with AUC 0.45, worse than chance. Eating, drinking and reaching also look down.
- **Decision:** do not add head pitch as phone evidence on this data. Keep the cache for later (for example gaze toward a mounted phone, which is a negative).

## Follow-up | possession truth (timing-v3)

> [!warning] All timing replays above used the stock COCO YOLO11s phone class
> `grip-v1` `p` comes from `phone-tools/yolo11s.pt` (class 67, 640 px), copied from `phone-v1` (`texting_phone_replay.py`), **not** the shipped `det_v2d`. On the 600 blind reviewed frames YOLO11s scores AUC 0.895 vs `det_v2d` 0.957. A `det_v2d` rerun is in progress (`syndd-wide/v2d-v1/`).

Script `scripts/texting_timing_possession.py` (4 tests). Each call/texting event classed from the blind reviewed frames: **possession** (≥ 1 held-phone frame) 54 (calls 37, texting 17), **no possession** (all frames no phone) 12 (calls 1, texting 11), **unknown** 14.

| Rule (YOLO11s) | Possession hits /54 | Calls /37 | Texting /17 | False starts | Per hour | Alerts in no-possession events | Median delay |
|---|---:|---:|---:|---:|---:|---:|---:|
| Current 0.39 s | 35 | 24 | 11 | 30 | 38.27 | 5 | 0.8 s |
| Hold 5 s, 60%, 0.25 (rule winner) | 36 | 27 | 9 | 7 | 8.93 | 1 | 2.4 s |
| Hold 3 s, 80%, 0.25 | 35 | 27 | 8 | 6 | 7.65 | 0 | 1.8 s |
| Hold 1 s, 80%, 0.4 | 32 | 22 | 10 | 3 | 3.83 | 0 | 1.3 s |

With possession truth, windowed timing keeps the hits (36 vs 35) and cuts false starts about 4×. Alerts during texting with no phone in view almost vanish.

## Rerun with the shipped detector det_v2d (v2d-v1)

`det_v2d` ONNX max phone score cached at the same 5 Hz ticks for all 20 videos (48,745 ticks, about 48 min on CPU, `scripts/texting_v2d_cache.py`, `texting_v2d_replay.py`, 5 tests). Frame AUC on the 600 blind frames: 0.963 (held vs no phone). Possession grid checked by Cursor.

| Rule (det_v2d) | Possession hits /54 | Calls /37 | Texting /17 | False starts | Per hour | Median delay |
|---|---:|---:|---:|---:|---:|---:|
| Current 0.39 s | 37 | 23 | 14 | 14 | 17.9 | 0.6 s |
| Shipped `rules.yaml` (approx., 1 s, 60%, 0.40) | 35 | 21 | 14 | 10 | 12.8 | 0.8 s |
| **Hold 5 s, 60%, 0.25 (rule winner)** | **45** | 30 | 15 | **4** | **5.1** | 2.4 s |
| Hold 3 s, 80%, 0.25 | 44 | 29 | 15 | 2 | 2.6 | 1.8 s |
| Hold 5 s, 60%, 0.5 | 44 | 29 | 15 | 1 | 1.3 | 2.7 s |

Action-label truth, same winner: 46/80 hits, 4 false starts (5.1/h), vs YOLO11s current rule 39/80 and 30.

> [!success] Best offline result so far
> Shipped detector + 5 s hold window: **45 of 54 held-phone events (83%) at 5.1 false starts per hour, median alert 2.4 s after the event starts.** Inside industry timing (2–5 s). Development set only: the same 10 drivers chose the window and the detector thresholds.

> [!warning] `.pt` and ONNX disagree for the same detector
> On 50 frames the max phone score differed by up to 0.21 between ultralytics `.pt` and the repo ONNX loader. The Pi runs an NCNN export. Which of the two the Pi build matches is unknown, and NCNN cannot run on this laptop (blocked by Application Control). Check NCNN against ONNX on the Pi before trusting these numbers there.

## Pi check | NCNN on the real Pi (2026-12-22)

> [!success] The Pi build gives the same answers as the ONNX results above
> 600 blind SynDD val crops scored on the Pi 5 with the shipped `det_v2d` NCNN builds from `~/rtdms-repo` (2 threads, live runtime running alongside). At the shipped 0.40 threshold, FP32 and INT8 both match laptop ONNX exactly: **recall 83.8%, precision 95.2%, accuracy 93.2%, false positives 2.1%, AUC 0.960** (167 held, 334 not held). Largest score difference 0.05 (FP32) and 0.08 (INT8); no frame changes side of 0.40.

- Speed on the Pi with the live runtime running alongside: FP32 median 52 ms, p95 65 ms; INT8 median 61 ms, p95 68 ms per 512 px frame. INT8 was not faster here (the model card claims about 20% faster, measured without that load). Peak 73.6 °C, no throttling.
- At about 5 Hz the detector needs roughly a quarter of one core.
- The ultralytics `.pt` path is the odd one out; ignore `.pt` numbers.

## Verification

Control reproduced exactly (39/80, 30 starts). Independent rerun gave a byte-identical `grid.json`; 11 tests passed; ruff clean.
