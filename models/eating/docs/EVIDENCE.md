# Eating and drinking evidence

Environment — laptop RTX 4060 / x86_64, SynDD A1 rear view (monochrome daylight, not active IR).

## Data and ROI

V1 and v2 have identical frame counts.

| Split | NORMAL | EATING | DRINKING |
| --- | ---: | ---: | ---: |
| Train | 70,723 | 6,335 | 2,158 |
| Validation | 30,980 | 2,540 | 860 |

Validation streams total 2.77 h. Test streams total 3.99 h, including DAD (3 drivers).
V2 calibrated ROI on 138 videos with 0 fallbacks. Crop side was 448/568.5/696 px
(min/median/max) versus ~1080 px in v1. There were 43 truncated tails (<2 s) and 0 extraction failures.

## Frame validation at the best epoch

| Model | Macro-F1 | EATING recall | DRINKING recall |
| --- | ---: | ---: | ---: |
| V1 frame | 0.558 | 0.17 | 0.52 |
| V2 frame | 0.602 | 0.29 | 0.61 |

## Event validation

Best DRINKING result for each model in a 96-point filter sweep with a 5 FA/h budget.

| Model | DRINKING caught | FA/h | Selection |
| --- | ---: | ---: | --- |
| V1 frame | 14/20 | 3.64 | |
| V2 frame | 18/20 | 3.27 | |
| V2 GRU, in-sample features | 10/20 | 1.09 | Rejected due to stacking leak (train loss 1e-5) |
| V2 GRU, out-of-fold (OOF) features | 19/20 | 1.46 | Kept |
| V2 mean(frame, OOF GRU) | 20/20 | 4.0 | |

No EATING configuration in any model met ≤5 FA/h. The best result at ≤10 FA/h
was v2 frame, 6/20 @5.55 FA/h. The OOF GRU at an EATING entry threshold of 0.99
caught 11/20 @36.3 FA/h and 9/20 @20.0 FA/h with a 3 s minimum on-time.
EATING is disabled in the product pending validation on real eating data.

> [!note] Correction (Claude, reviewer)
> The WP9a brief said "0 EATING events at ≤10 FA/h for every model". That was wrong: it holds
> for the GRU heads only. The v2 frame model reached 6/20 @5.55 FA/h (above). Neither meets the
> ≤5 FA/h budget, so the decision to disable EATING is unchanged.

| Product comparison | Validation DRINKING | Test DRINKING | Test EATING |
| --- | --- | --- | --- |
| Existing held_food3 | 14/15 @0 FA/h | 16/18 SynDD + 2/2 DAD | 13/19 @10.15 FA/h |

The held_food3 protocol counted 15 validation drinking events versus 20 here, so
the scores cannot be compared directly. [held_food3 IR report](../../distraction/action_v1/ir_report.md)

| Frozen configuration test set | Result |
| --- | --- |
| SynDD (10 drivers) | DRINKING 16/20 (0.80), 11.55 FA/h, precision 0.38, median delay 1.15 s. 25 of 31 false alarms from one driver (syndd_30932, 91.9 FA/h); the other 9 drivers: 6 |
| DAD true IR (3 drivers) | DRINKING **0/2**, 86 false alarms = **67.8 FA/h** (84 on dad_Tester1, mostly normal driving) |
| Combined | DRINKING 16/22 (0.727), 29.6 FA/h, precision 0.14. EATING disabled (20 GT events not scored) |

Scored once on 2026-11-22 (`runs/final_test/events.md`), config frozen beforehand, nothing tuned
after. **The test set does not confirm the validation result** (val 19/20 @1.46 FA/h): recall
fell to 80% on SynDD and the model fails on the only true-IR data. Likely causes, not yet
tested: (1) IR domain gap — training data is daylight monochrome SynDD; (2) geometry mismatch —
DAD is scored on full-frame close-up crops, not the face-calibrated crop the model was trained
on; (3) 20 events per split make both val and test noisy (±1 event = ±5 points).
On the same test drivers the existing `held_food3` product (models/distraction) scored 16/18
SynDD + 2/2 DAD at ~1–1.6 FA/h (different event counting), so **this component does not yet
beat the existing product** and should not replace it.

CPU benchmark of the final FP32 frame model (`artifacts/benchmark_v2/benchmark.md`, **laptop**
Intel x86_64, 32 logical CPUs, ORT 1.31): 0.94 ms/frame at 3 threads (1.59 ms at 1 thread),
preprocessing 0.69 ms (1280x720 gray), peak RSS 98 MiB, model 6.1 MB. Raspberry Pi 5: not
measured.

## ONNX and quantization

V2 frame FP32 export with features had maximum absolute parity errors of 9.7e-7 for
logits and 5.8e-6 for features. Deploy FP32 (6.1 MB).

Static INT8 QDQ evaluation used 34,380 v2 validation frames. FP32 macro-F1 was 0.602.

| Calibration | Argmax agreement | INT8 macro-F1 | Notes |
| --- | ---: | ---: | --- |
| MinMax | 61.5% | 0.320 | |
| Percentile | 75.3% | 0.321 | DRINKING recall 0.05 |
| Entropy | 61.5% reported | 0.320 reported | Reported identical to MinMax, under investigation |

The Entropy and MinMax reports both showed 61.53% argmax agreement and mean
absolute probability delta 0.324054. Percentile showed 75.29% agreement. Source review
confirmed the selected calibration enum reaches ONNX Runtime and metrics are computed
from a fresh staged export. Activation-scale differences remain unverified.

## v3: EatSense + NIR-style RGB (2026-11-22) — current product model

**What changed.** Added EatSense (Univ. of Edinburgh, academic use; user-approved download,
11.7 GB): 135 + 6 test frontal meal videos with per-frame labels. RGB stored as red-weighted
gray (B,G,R = 0.05, 0.25, 0.70) as a near-IR proxy. Label fixes found by reviewing crops:
"move hand towards mouth" also covers cups → labelled by the following action (eat/drink,
≤2 s) else skipped; "chewing" skipped; "food in hand at table" kept as NORMAL (hard negative).
Face detection on EatSense needed 192 px tiles (640 px: 0/6 videos calibrated; 192: 5/6);
24/141 videos still fell back and were dropped. Training = SynDD v2 + EatSense, source×class
balanced. EBDD (real food in a car, RGB) added as eval only, same 4 test drivers as held_food3.
Frame model only (the OOF GRU was trained on v2 features).

**Val (choices made here only).** SynDD drinking 0.85 @2.18 FA/h; SynDD eating 0.05 @2.96
(0.20 @8.5); EatSense eating 0.54 @3.42 FA/h (bite-level events); EBDD val eating 1/2 videos,
0 FA (2 videos only). Frozen: enter DRINKING 0.6, EATING 0.7, min_on 0.4 s, ema_tau 0.3 s.

**Test, scored once with the frozen parameters:**

| Test set | DRINKING | EATING (diagnostic; disabled in product) |
|---|---|---|
| SynDD, 10 drivers | **17/20 @3.35 FA/h** | 3/20 @11.0 FA/h |
| DAD true IR, 3 drivers | **2/2 @1.58 FA/h** (product config, EATING off: 2/2 @3.94) | no events; 39.7 eating FA/h on IR normal driving |
| EatSense official test | — | 18/44 bite events, precision 1.0, 0 FA/h |
| EBDD real food in car, 4 drivers | — | 1/4 eating videos, 5.8 FA/h |

- **Drinking: 19/22 (86%) on test, incl. 2/2 on true IR** (v2 was 0/2 @67.8 FA/h on DAD).
  Meets the ≥85% recall target on these test sets; FA/h 3.4–3.9 is above the ~1–1.6 of the
  existing held_food3 product (18/20 there), so the two are now roughly comparable, not a clear
  win either way.
- **Eating: still not usable in a car.** Learns eating in EatSense's own domain (no false
  alarms, 41% of bites) but transfers poorly: EBDD 1/4, SynDD 3/20 @11 FA/h, 39.7 FA/h on IR.
  Kept disabled. Needs in-car eating data (Drive&Act labels, own recordings).
- Laptop live replay with v3 (paced to real time): 30 FPS (camera rate), model 1.4 ms, host
  latency p50 4.2 ms, RSS 226 MiB. Pi: not measured.

## v4: + Drive&Act in-car eating (2026-11-22) — rejected, v3 stays the product model

**What changed.** Added Drive&Act (Fraunhofer IOSB / KIT, research use only; official site down,
user-approved Kaggle copy `mbonyani/drive-and-act`: official `iccv_activities_3s` labels + Kinect
colour video, 15 fps 960x540, passenger-side A-pillar view, 15 drivers, real food in a real car).
Importer `driveandact_segments` merges the 3 s label chunks per annotation; official split 0 by
participant (train 10 / val vp14, vp15 / test vp5, vp11, vp13). Mapping: eating → EATING,
drinking → DRINKING, preparing_food and entering/exiting/door-outside → SKIP, everything else
(reading, phone, laptop, opening/closing bottle, ...) → NORMAL. Face ROI with 320 px tiles
(640: 29/30 videos calibrated, 320: 30/30). Train frames: EATING 6,996, DRINKING 1,449, NORMAL
75,230. Claude reviewed crops: drinking shows the bottle at the mouth in ~9/12 crops, eating shows
food or hand at the mouth in ~half (rest is chewing between bites); the view is tilted ~40°.
Training = SynDD v2 + EatSense + Drive&Act, source×class balanced; best epoch 11, val macro-F1
0.622. Unlabelled Drive&Act gaps (~40% of stream time) count as non-target time for FA/h.

**Val (choices made here only).** Shared parameters frozen before test: enter EATING 0.7,
DRINKING 0.5, min_on 0.8 s, ema_tau 0.3 s (the lowest-FA option among configs with ≤5 FA/h on
both car sets). Val at that setting: SynDD drinking 18/20 @2.91 FA/h; Drive&Act drinking 6/10
@0.64; Drive&Act eating 9/13 @0.68 (all 9 from vp14, vp15 0/4); SynDD eating 0.25 @9.3.

**Test, scored once with the frozen parameters (`runs/mnv3_v4/test_*`):**

| Test set | v4 DRINKING | v4 EATING | v3 for comparison |
|---|---|---|---|
| SynDD, 10 drivers | 16/20 @5.96 FA/h | 4/20 @34.9 FA/h | drinking 17/20 @3.35 |
| DAD true IR | 2/2 @33.1 FA/h | — | drinking 2/2 @1.58 |
| Drive&Act, 3 drivers | 2/10 @0 FA/h | 4/29 @0.48 FA/h | not trained on it |
| EatSense official test | — | 5/44 @0 | eating 18/44 |
| EBDD real food in car | — | 0/4 videos | eating 1/4 |

- **The test set does not confirm validation.** Drive&Act eating fell from 9/13 (val) to 4/29;
  drinking is worse than v3 on every car test set, and DAD IR false alarms rose from 1.6 to 33 FA/h.
  Drive&Act val has only 2 drivers and one of them supplied every caught eating event, so the
  val estimate was noisy. **v4 is rejected; `configs/inference.yaml` stays on `eating_v3.onnx`.**
- Likely causes, not tested: the tilted passenger-side view is far from the mirror camera, a third
  source dilutes the drinking signal, and eating labels cover chewing time with no visible food.
- The SynDD/DAD/EatSense/EBDD test sets have now been scored for v2, v3 and v4. Further model
  choices made by comparing test results would overfit them; the next comparison needs new test
  data (own NIR recordings).

## v5: + Drive&Act mirror NIR clips (2026-11-22) — rejected, v3 stays the product model

**What changed.** Kaggle `stefanogiannini/drive-act-midlevel-clips-mixed-subset`: Drive&Act
midlevel clips (≤3 s, 30 fps, 1280x1024) from the **inner_mirror NIR camera** (same position and
modality as the product camera), sorted into train/test folders by activity. No participant IDs.
Claude compared faces: the test folder shows 3 people who do not clearly appear in train, and its
23 drinking clips match the 24 of the official test split (vp5/11/13), so the folder split is
probably by driver (not provable). Importer `dna_mirror_clips` (one segment per clip, static ROI
[0.42, 0.02, 0.92, 0.65] measured on 300 train-clip faces), val = 15% of train clips stratified
by label — **same drivers as train**. Train frames: EATING 2,798, DRINKING 1,652, NORMAL 53,476.
Crops reviewed: food visible in the hand in most eating crops, bottle clear when drinking.
Training = SynDD v2 + EatSense + mirror clips (mirror weight 2.0). Best val macro-F1 0.681.

**Frozen on val:** enter EATING 0.8, DRINKING 0.6, min_on 0.4 s, ema 0.3 s. Mirror val clips:
eating 15/18, drinking 11/11, 0.5–0.8% of NORMAL clips flagged.

**Test, scored once (mirror clips at clip level, other sets as events):**

| Test set | DRINKING | EATING |
|---|---|---|
| Mirror NIR clips (3 new drivers) | 10/23 clips, 2/679 NORMAL clips flagged | **0/40 clips** |
| SynDD, 10 drivers | 18/20 @11.2 FA/h | 8/20 @41.4 FA/h |
| DAD true IR | 2/2 @5.5 FA/h | — |
| EatSense official test | — | 12/44 @0 FA/h |
| EBDD real food in car | — | 0/4 videos |

**Diagnostic (threshold-free, not used for any choice):** clip-mean probability AUC vs NORMAL clips.
Val: eating 0.999, drinking 0.997 → val leaked driver identity. Test: **drinking 0.967** (median
drinking clip p 0.41 vs NORMAL 0.015 — strong signal, thresholds mis-set by the overconfident
val), **eating 0.820** (median eating clip p 0.028 vs NORMAL 0.020 — weak signal on new people).

- **Root cause: no honest validation.** Clip-level val shared drivers with train, so it rewarded
  memorising people; every threshold chosen there was too high for new drivers.
- Drinking on the mirror camera is learnable from this data; eating mostly is not yet (12 training
  drivers, food often below the crop).
- The mirror test folder has now been scored once. Any v6 scored on it must say so.

## v6: mirror clips with driver-held-out validation (2026-11-22)

**Driver IDs recovered.** Clips in each activity folder, ordered by their number, follow the
official inner_mirror chunk rows sorted by participant as the string `vpN` (checked on test
drinking: lengths line up chunk by chunk for vp11, vp13, vp5). Anchors = clips whose frame count
matches chunks of exactly one participant; anchor order is monotonic (2 out-of-order anchors in
34 activities, discarded via longest non-decreasing subsequence). Driver blocks are contiguous, so
each clip gets the set of participants between its neighbouring anchors
(`scripts/mirror_driver_split.py`). The train folder holds exactly the 10 official train drivers;
the test folder holds vp5/vp11/vp13. **Val = vp1 + vp10 held out** (15 eating, 18 drinking, 310
other clips); train = clips certainly from the other 8 drivers (42 eating, 48 drinking);
1,175 clips that could belong to either side are dropped. Face clustering was tried first and
rejected (anchor purity 95/194).

**Honest val (held-out drivers), clip-mean AUC vs NORMAL clips:** drinking **0.990**, eating
**0.295**. Eating has no transferable signal from 8 drivers / 42 clips. Frozen on val: clip-level
DRINKING 0.3 (val 12/18, 0.36% NORMAL clips flagged); event config from SynDD val: enter DRINKING
0.7, EATING 0.9, min_on 0.4 s, ema 0.3 s (SynDD val drinking 17/20 @2.9 FA/h).

**Test, scored once.** The mirror test folder was already scored once for v5 (disclosed).

| Test set | v6 DRINKING | v6 EATING | v3 product for comparison |
|---|---|---|---|
| Mirror NIR clips, 3 new drivers | **14/23 clips, 2.36% NORMAL clips flagged** (9 of 16 from working_on_laptop) | 0/40 | not trained on it: 0/23 at its 0.6 threshold (max clip p 0.47); 7/23 with 5.2% flagged at 0.3 |
| Mirror clip AUC (threshold-free) | **0.925** | 0.593 | drinking 0.844, eating 0.413 |
| SynDD, 10 drivers | 16/20 @4.84 FA/h | 1/20 | 17/20 @3.35 |
| DAD true IR (front view) | **0/2** | — | 2/2 @1.58 |
| EatSense official test | — | 3/44 | 18/44 |
| EBDD | — | 0/4 | 1/4 |

- **Drinking on the product camera position (mirror NIR): v6 is clearly better than v3**
  (14/23 vs 0/23 at each model's frozen threshold; AUC 0.925 vs 0.844). It is slightly worse on
  SynDD and misses both DAD front-IR events. Camera position decides which matters; the product
  camera is mirror-mounted NIR.
- **Eating: not achievable with the public data available.** Every route has now been tried
  (SynDD, EatSense, EBDD, Drive&Act colour, Drive&Act mirror NIR with honest validation); on new
  drivers the best eating AUC is ~0.6. It needs many more drivers eating in front of the product
  camera.
- `configs/inference.yaml` still points at v3; switching to v6 is a product decision recorded
  separately.

## Live replay and remaining evidence

Laptop live replay used the v1 model before the temporal head. It measured 145 FPS,
1.1 ms model time, host latency p50 4.0 ms, and RSS ~233 MiB. Pi measurements are pending.

Thresholds were chosen on validation only. The frozen test configuration is to be
scored once. Claude reviewed SynDD crops and found that eating labels often show no
food. DAD is the only true-IR data (3 drivers, drinking only).

- Pi 5 benchmark and soak.
- Real NIR camera recordings.
- Eating data from Drive&Act annotations, own recordings and EBDD.
