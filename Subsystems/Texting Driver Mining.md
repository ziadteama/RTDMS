# Driver-held-out mining and phone position

**Decision** Keep the earlier model for offline comparison. Reject both new changes for deployment. The requested 80% independent fresh-alert recall remains unproven. The original independent test was not opened this round.

All performance numbers, sample counts and timings are measurements from local runs on the existing [SynDD A1 release](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/) or arithmetic from those measurements. Other numbers are experiment settings, identifiers or user requirements. No new recordings.

## Matched development replay

The same 10 development drivers contributed 20 IR videos, 40 texting intervals and 0.91444 labeled negative hours. The same input validity applied throughout, with zero mask differences in the repeat face pass. High threshold 0.25, low threshold 0.15, persistence 0.39 seconds, 5 Hz replay. Coverage counts carry-ins. Fresh hits require a new alert inside a texting clip. False counts include both new onsets and alerts already active when a negative clip starts. Delays are among fresh hits only, excluding compute and actuators.

| Model and rule | Coverage | Fresh hits | New false + carry | False/h | Median / p95 delay in s |
|---|---:|---:|---:|---:|---:|
| Large action only | 32/40 | 23/40 | 32 + 11 | 47.0 | 1.0 / 12.0 |
| Large with phone heatmap | 32/40 | 23/40 | 28 + 11 | 42.6 | 1.0 / 12.0 |
| Phone heatmap plus near-face suppression | 29/40 | 21/40 | 25 + 10 | 38.3 | 0.8 / 9.8 |
| Requiring a low phone for full confidence | 26/40 | 20/40 | 24 + 8 | 35.0 | 1.1 / 6.6 |
| Fresh Small control | 33/40 | 25/40 | 80 + 19 | 108.3 | 1.2 / 12.6 |
| Fresh Small with extra weight on errors | 32/40 | 24/40 | 98 + 38 | 148.7 | 1.3 / 8.4 |

The two Small runs isolate sample weighting. Comparisons across sizes also change model capacity and training. No result is a road-use rate. The development data has been reused for selection, negative exposure is short and the number of drivers is small.

## What failed

The phone-aware model recorded seven call-related false counts. All seven were already on at the start of the call label. Across these intervals, only 13 sampled ticks (2.6 s) were active during calls. Near-face suppression changed the mix to six carry-ins and one new onset, with seven total. It cost two fresh texting hits. A heatmap peak close to a face is an imperfect proxy for a phone at the ear.

The driver-held-out pass grouped both videos per driver. Each training example received a score from an ImageNet-initialized MobileNetV3 Small trained for three epochs on the other folds. Verified 47 distinct training drivers, 32,016 unique video and time combinations, zero driver overlap per fold. Fold sizes were 10,782, 11,871 and 9,363. We doubled training weight on 5,694 negatives with score at least 0.15 and 1,434 positives with score at most 0.10. The matched Small models used the same initialization, augmentation, shuffle schedule and five epochs. Both exported successfully with maximum absolute logit error below 0.00003 on the eight-example check. Weighting difficult positives and negatives together made false alerts worse. This test cannot isolate which group caused the regression.

Longer confirmation can hide the problem. With the Large action-only model, high 0.55 and dwell 1.59 s yielded two false counts (2.19/h), but only 20/40 fresh hits. Median fresh delay was 1.7 s and p95 was 5.4 s. This setting misses half the clips. No active configuration was changed.

## Checkpoint

Cursor workers wrote the out-of-fold miner, paired fitting, CPU comparison, relative positioning and matched ablation scripts and tests. Astra reviewed the split, ran the jobs, checked the exports and added a boundary audit. The local worktree is RTDMS-texting on phone/texting-ir, uncommitted. Metrics are under D:/rtdms-data/texting-ir-clean/syndd-wide in oof-v1, mined-v1 and relative-v1. No raw frames or landmarks are in the archive. The runtime remains unchanged, fusion owns alerts and the Pi has not been benchmarked. The automatic goal tracker reported usageLimited.

Scoped Ruff passed and Graphify was updated. All 142 texting tests passed. The full distraction suite had 300 passes and the same four pre-existing failures in test_demo_fixes.py. Two export warnings. The following local verification commands run from models/distraction with existing environments and caches.

~~~powershell
$env:PYTHONPATH='src;scripts;../../fusion/src;../face/src'
& ../../.venv/Scripts/python.exe -m pytest (Get-ChildItem tests/test_texting*.py).FullName -q
& ../../.venv-eval/Scripts/python.exe scripts/texting_trial_audit.py
~~~

The source archive overlays the existing checkout. To reproduce from raw training inputs in an isolated output root, call texting_mine.collect(), then p = texting_oof.run(*data) and texting_mined_fit.fit(data[0],data[1],p). Run texting_mined_eval.py for paired validation. For geometry run texting_relative.py and texting_relative_eval.py with the prior joint model and validation caches. The separate longer.json diagnostic repeats the four rules with high values 0.35, 0.55, 0.70 and dwell values 1.19, 1.59, 1.99.

**Next Cursor task** Use Graphify first. Audit unclear transition labels and handset visibility on public training drivers only. Compare weighting negatives alone with the saved matched control before any extra model complexity. Distinguish genuine phone use from reaching for or lowering a phone, retain fresh and carry-in reports and do not reopen the old test. A new independent result requires additional explicitly labeled drivers. Keep live alerts off.

Save a done, next and open issues note after each checkpoint. If Cursor stops, Astra reads the latest note and diff including untracked files, reruns checks and finishes the same task without restarting or skipping. Return the next job to Cursor when available.

### Negative-only trial and transition audit
Measured locally on the SynDD development split, 10 drivers, 20 videos, 40 labeled texting events. At the existing 0.25 threshold with 0.39 s dwell, negative-only weighting produced 22 fresh hits (55%), 29 active overlaps, 140 false starts over 0.91444 labeled negative hours (153.10/h). Median fresh-hit latency 1.60 s and p95 11.60 s. Matched unweighted control had 25 fresh and 99 false. Reject the change. No test use or live changes.

Measured on training data only, 5,694 of 32,016 frames had hard-negative weights boosted. Within 2 s of an action boundary, 1,538/7,456 sampled frames were hard (20.6%) vs 5,590/24,560 in the middle (22.8%). Trimming transitions alone lacks support. The proxy phone score passed 0.25 on 196/717 matched difficult texting frames vs 657/1,895 other matched texting frames. This is detector evidence only. Actual handset visibility and reaching vs lowering remain unverified.

Run scripts/texting_negative_fit.py and scripts/texting_transition_audit.py under .venv, scripts/texting_negative_eval.py under .venv-eval. Measured export max logit error 0.00001955. Artifacts in syndd-wide/negative-v1. Verification measured 174 texting tests passed, 2 warnings, Ruff lint and formatting clean for 8 new files. Graphify updated.

### Night development protocol before fitting
[Author dataset](https://www.kaggle.com/datasets/anouarbenkhalifa/3mdad-multimodal-driver-action-distraction) for local academic research only. Catalog measured 5,544 selected IR2 TIFFs every sixth source frame across 304 clips of 19 drivers. Keep all original files. No release of data or weights. Front dashboard Kinect differs from mirror. Prior sparse diagnostics touched all drivers, so this cannot certify the independent goal.

Proposed design settings (estimates) — sorted driver IDs round robin into 5 folds. No driver overlap. Keep original orientation. Reset tracker once per clip, include acquisition delay, compare raw high byte to fixed square-root brightness correction before model training. First single-frame probe was invalid because acquisition needs several ticks. Sequential pilot on first driver showed intermittent face validity. Measure validity and attainable dwell before fitting. Freeze scoring rules before fold evaluation. No clip length, subject IDs or filenames as features. Only actions 5 and 6 count as texting per source labels. No continuous-drive inference from isolated clips. Report source-frame delays and negative exposure in frames until timebase verified, label timing conversions as estimates.

### IR2 sequential audit and locked development run
Measured locally, all 5,544 selected files passed catalog and CRC checks. Independent sequential replay of 304 clips, including 38 texting clips, ran the LiteRT face model with cold start per clip. Raw high byte gave 2,135 valid ticks and at most 29/38 fresh starts even with perfect scores. Square-root brightness correction gave 2,263 valid ticks, 364/644 on texting clips, and at most 32/38 starts. Median earliest start among those possible was 42 source frames in both. A centered search region diagnostic improved total valid ticks to 2,629 but still capped at 32/38. These are measured availability ceilings under the sampled clock, not classifier results. Keep original search region. No face validity bypass.

Proposed fixed settings before model scoring (estimates) — use square-root transform, independent ImageNet MobileNetV3 Small per fold, seed 411, 6 epochs, square-root inverse-frequency weighted 16-action training. Evaluate each driver once using an exported CPU ONNX model trained on the other folds. Sum probabilities for actions 5 and 6. Existing fusion with thresholds 0.25 and 0.15, dwell 0.39 seconds, cold start per clip. Assume 30 source frames/s and sampled 5 Hz solely for simulation. Report both measured source-frame delays from clip start and estimated clock values. A trimmed clip does not give continuous alert latency. No changes to Pi, fusion or deployed behavior.

### Night grouped development result
Measured locally, fresh starts 10/38 (26.3%) across 19 held-out drivers pooled over 5 folds. Action 5 had 6/19 and action 6 had 4/19. Of 28 misses, 6 could never reach dwell on the validity masks and 22 had a long enough valid run but no qualifying score sequence. Negative starts 0 across 266 trimmed clips. Only 1,899/4,900 sampled negative ticks were face valid. Measured negative exposure 28,727 original frames by archive member count. Estimated exposure 0.266 h at assumed 30 Hz, observed 0 starts per estimated labeled hour. The script uses full sample intervals, estimated 0.272 h, also zero. Too short and fragmented to validate a low false-alert rate. Measured median and nearest-rank p95 from trimmed clip start among hits were 63 and 72 source frames, estimated 2.1 and 2.4 s. Real camera performance unknown. No promotion.

Verification — independently recomputed every onset with Texting and fusion, checked all masks, file hashes, driver partitions and exports. Maximum measured probe logit error 0.00005752. Measured 198 texting tests passed, 8 warnings, Night Ruff and format clean, graph updated. Artifacts OUT/night-dev/fit-v1. Coverage replay matches coverage.json exactly. To reproduce in a fresh output directory run scripts/texting_night_coverage.py in .venv-eval then use replay.json as coverage.json, scripts/texting_night_fit.py in .venv, scripts/texting_night_eval.py in .venv-eval. No test or camera used.

Next hypothesis — measure how many misses come from requiring sustained high scores on brief clips. Use training drivers only inside each outer fold for any calibration. Compare a direct binary auxiliary loss against the fixed multiclass baseline. Preserve dwell and validity for matched comparison. Keep driver-independent evaluation separate from certification.

### Auxiliary trial design before training
Measured baseline diagnostics on the prior held-out development replay — 23/38 positive and 33/266 negative clips had at least one valid tick at or above 0.25. Only 10 positive clips sustained the dwell. Removing dwell alone would admit false starts and cannot meet the goal.

Proposed trial settings (estimates) — same folds, seed, epochs, images, face masks, optimizer, ONNX shape, score and fusion settings. Add binary cross entropy to the original multiclass loss, weight positive terms by 4, keep training labels and model output unchanged. Use the difference of log-sum-exp of texting classes and all other classes. This directly trains the sum of the two texting probabilities used at inference without another runtime model. No calibration or threshold selection. Paired replay uses exact negative frame counts with assumed 30 Hz timing.

### Auxiliary trial result
Measured on 19 grouped Night development drivers — 12/38 fresh hits (31.6%) vs 10/38 baseline, gaining 6 and losing 4. Fold hits changed from [0,1,4,2,3] to [3,4,4,0,1]. Measured 4 false starts across 3 of 266 negatives, actions 1, 16 twice and 9. Estimated 15.04 starts per labeled hour using measured 28,727 negative frames at assumed 30 Hz (0.266 h). Measured median and p95 hit offsets 42 and 126 source frames from trimmed clip start, estimated 1.4 and 4.2 s. A single threshold crossing appeared in just 29/38 positive clips and 41/266 negatives. Retain dwell and reject promotion. No independent confirmation.

Verified 304 masks per arm, rechecked starts through Texting and fusion and confirmed maximum auxiliary export error 0.00005532. Measured 212 texting tests passed, 8 warnings. Ruff and formatting clean, graph updated. New scripts texting_night_aux.py and texting_night_compare.py. Use paired.json under aux-v1 for original-frame exposure. Raw metrics.json assumes full sampled intervals.

Next controlled trial — transfer the preexisting train-only SynDD unweighted Small checkpoint into the original Night multiclass baseline. Replace final layer via unchanged fresh(), identical grouped schedule and controls, no auxiliary loss or threshold selection. Keep output separate.

### SynDD to Night transfer
Measured development result across the same 19 drivers and 38 positives — 22 fresh hits (57.9%), gaining 14 and losing 2 vs ImageNet. Measured fold counts [6,5,4,4,3]. Measured 9 false starts on 9 of 266 negative clips, across actions 1, 3, 8, 9, 14 and 16. Estimated 33.84 per labeled hour using 28,727 measured frames at assumed 30 Hz (0.266 hours). Median and p95 first offset 51 and 114 frames among hits, estimated 1.7 and 3.8 seconds. At least one valid crossing on 34/38 positives. Matched mask and onset checks passed. Maximum measured export error 0.00002289. See transfer-v1/paired.json.

Diagnostic only — rank each clip by its largest minimum score over any three consecutive ticks, treating missing scores as zero only in this diagnostic. Measured clip AUROC 0.811 ImageNet, 0.844 auxiliary, 0.833 transfer. The transfer gain at the fixed threshold includes a general rise in scores on negatives. No promotion. These trimmed dashboard clips cannot establish performance on an independent mirror camera.

### Matched combined trial and denser validity study
Use the train-only SynDD initialization above, with the unchanged Cursor auxiliary trainer, output OUT/night-dev/transfer-aux-v1. Same folds, fixed operating point. Compare to transfer-v1 and fit-v1. No changes to model selection or prior artifacts.

Rechecked the [author's Night description](https://sites.google.com/site/benkhalifaanouar1/6-datasets) for action labels and dashboard view. The [current DMD release](https://github.com/Vicomtech/DMD-Driver-Monitoring-Dataset) still excludes infrared. No verified 3MDAD Night acquisition frame rate. [Original public Night source](https://www.kaggle.com/datasets/anouarbenkhalifa/3mdad-multimodal-driver-action-distraction) remains local only.

Proposed diagnostic settings (estimates) — replay the face tracker at 15 Hz assuming 30 Hz source, using original frames 1,3,5,... instead of 1,7,13,... . Keep classification at original 5 Hz. Use each existing ONNX model only on its held-out drivers. Feed invalid ticks at full face rate to reset immediately. Valid non-classifier ticks are unsampled, never substitute a synthetic score. Keep fusion and dwell unchanged. Report raw exposure, cold-start ceilings and paired gains/losses including every miss. This tests whether slow face acquisition inflated missed events. Higher sampling is neither a hardware benchmark nor a new independent test.

Measured catalog counts — 16,328 frames at stride 2, 10,611 missing before retrieval. Reuse texting_night.catalog with STEP set to 2 in process, require_crc on existing files, save only missing members under extra/3mdad-ir2 using three threads and batches of 100. Reuse one public archive redirect in RAM as above. After complete() passes write rows to extra/night-two.json atomically. Never call the original run() with changed STEP because its fixed filename would replace night-six.json.

### Combined result
Measured on the same 19 development drivers — combined transfer and auxiliary loss produced 18/38 fresh hits (47.4%), 1 gained and 5 lost versus transfer alone. There were 7 false starts across 266 negative clips vs 9 for transfer alone. Estimated 26.32 per labeled hour from 28,727 original negative frames at assumed 30 Hz. Measured median and p95 delay from clip start 42 and 114 frames, estimated 1.4 and 3.8 s. Measured diagnostic AUROC 0.833, essentially unchanged from transfer alone. Measured largest probe logit error 0.00006176. Paired masks and onsets checked in transfer-aux-v1/paired.json. No promotion. No hardware benchmark.

Cursor delivered texting_night_dense.py and synthetic tests. Astra verified the code, .venv-eval import and all 219 texting tests (8 warnings). Night Ruff and formatting clean. Graph updated. Dense scoring waits for verified data.

### Full face cadence result
Measured on 16,328 original IR2 samples across 304 clips, 19 drivers. All files CRC checked. Under estimated 15 Hz face and 5 Hz classifier timing, the face gate passed 1,375/1,901 texting ticks and 7,653/14,427 negative ticks. A perfect classifier could produce fresh starts on only 27/38 positives (71.1%) at the existing dwell. Even allowing any classification phase, only 30/38 contained seven consecutive valid face ticks. This limitation is specific to the dashboard study, cold starts and assigned timing. It does not establish mirror performance.

Measured results. Each row uses 38 texting clips and 266 negatives. Hourly rates are estimates using 28,727 labeled negative source frames at assumed 30 Hz, estimated 0.266 hours. Delay columns are measured source-frame offsets from clip start among fresh hits.

| Model | Fresh | Gained vs sparse | Lost | False starts | Estimated per hour | Median | p95 |
|---|---|---|---|---|---|---|---|
| ImageNet | 10 | 3 | 3 | 0 | 0 | 39 | 84 |
| Auxiliary | 12 | 2 | 2 | 5 | 18.80 | 33 | 42 |
| Transfer | 18 | 1 | 5 | 10 | 37.60 | 30 | 174 |
| Combined | 14 | 1 | 5 | 6 | 22.56 | 36 | 144 |

Verified every onset with independent state replay, all masks and durations, all model hashes and held-out assignments. The 1,951 overlapping scores per model matched within 0.000001. OUT/night-dev/dense-audit.json holds the counts. All invalid ticks immediately clear state. No deployment.

Next diagnostic settings (estimates) — vary only face acquisition, using either centered single-tile search or local contrast enhancement (CLAHE limit 2, 8 by 8 grid) on the face branch. Keep original classifier images and rules. Assess validity ceilings before pursuing more training.

### Controlled face acquisition check
Measured perfect-score ceiling increased to 31/38 with centered search (region [0.2,0,0.6,0.8], tile 0.8) and fell to 26/38 with CLAHE. Every trial retained invalid resets. The transfer model achieved 21/38 with 13 false starts on centered search and 17/38 with 8 on CLAHE. Combined achieved 17/38 with 8 and 13/38 with 5 respectively. Same 266 negative clips. Estimated rates in that order 48.87, 30.08, 30.08 and 18.80 per labeled hour. Measured median/p95 offsets in source frames 36/120, 30/174, 30/144 and 30/138. Verified starts and common scores in dense-center-audit.json and dense-clahe-audit.json. No change adopted.

Further diagnostic only — with centered transfer, 30/38 positives and 31/266 negatives contain at least one pair of consecutive classifier scores at or above 0.25 without an intermediate invalid tick. These are clip counts, not alerts. Simply shortening dwell would still miss the goal and admit many false positives. Next investigate whether a short run of consistent visual evidence can be learned directly from training clips while retaining a separate strong-evidence requirement for early starts. Keep cold-start and timing assumptions explicit.

### Short sequence training protocol
Before fitting — compare equal grouped batches and training schedules. The existing transfer model shuffled frames independently. A matched control will separate changes due to grouping from those due to the new loss.

Proposed settings (estimates) — 4 training clips per batch, contiguous crops of at most 20 sampled frames within one clip, same train-only SynDD initialization, fresh Night action layer and 6 epochs. Each clip contributes the largest minimum texting logit margin across 3 consecutive sampled frames to a binary loss (positive weight 4, auxiliary coefficient 0.5 vs control 0). Keep the framewise multiclass objective in both arms. No temporal metadata or extra runtime model. Measured input lengths 7 to 40 sampled frames. Count all misses. Primary comparison uses existing dense validity, fixed fusion, and original-frame exposure. Report short replay separately if needed. No deployment or claim of independent certification.

### First temporal arm
Measured on full-cadence development replay — 24/38 fresh hits, 11 false starts on 266 negatives. Estimated 41.35 per labeled hour, median 1.0 s and p95 2.6 s from clip start at assumed source 30 Hz. Sparse replay measured 29/38 but missed invalid ticks. Measured 25/38 with centered face search and 12 false starts. Keep full-rate evaluation primary. No change to live code. Control training still running.

Next diagnostic — original IR2 dimensions measured 640 by 480. Test the face model on this native view using the same centered acquisition configuration, square-root correction and unchanged edge/size checks after converting coordinates to the existing 256 by 192 view. Compare against centered resized acquisition. The classifier still gets identical resized inputs. All face checks run locally on public data. No model deployment.

### Timing sensitivity, exploratory only
Measured native IR2 face branch check — only 22/38 possible starts with the longer dwell. This reduced availability. Retain the original resized view.
Measured exploratory offline replay with the original full-rate masks and a shorter dwell (proposed 0.19 s instead of 0.39 s, thresholds unchanged). The temporal arm produced 33/38 fresh hits (86.8%), across 19 drivers with at least one detection each. Of 266 negative clips, 27 generated 35 false starts. Measured negative exposure 28,727 original frames, estimated 0.266 hours or 131.58 false starts/h at assumed 30 Hz. Measured first median and p95 delays 24 and 72 source frames, estimated 0.8 and 2.4 s. Measured fold hits [6,8,6,7,6] and false starts [3,11,2,15,4]. Transfer baseline at the same shortened timing gave 27/38 hits and 34 false starts.

A separate CPU rerun of the ONNX models with texting_night_eval.DWELL changed in memory only reproduced every score, all masks and aggregate counts. Per-clip starts in OUT/night-dev/runloss-v1/short-verified.json. To reproduce call texting_night_dense.decide_clip using original manifest and dense masks, indexing nets by held-out driver and using only indices divisible by 3 for classification. Never overwrite the original dense.json. No live threshold change. This is a post-hoc diagnostic on repeatedly studied, trimmed dashboard clips. It does not meet the independent verification goal.

### Matched temporal controls
Measured on the same development set of 19 drivers, 38 texting and 266 negative clips. Exposure measured at 28,727 frames. All rates and seconds below are estimates at assumed 30 Hz. Dense validity runs on alternate frames, classification every sixth original frame. Early starts are a post-hoc diagnostic only.

| Training | Dwell setting | Measured fresh | Measured false starts | Estimated false/h | Estimated median / p95 s |
|---|---|---|---|---|---|
| Frame transfer | 0.39 s | 18 | 10 | 37.60 | 1.0 / 5.8 |
| Grouped control | 0.39 s | 21 | 10 | 37.60 | 1.2 / 3.2 |
| Three-score loss | 0.39 s | 24 | 11 | 41.35 | 1.0 / 2.6 |
| Frame transfer | 0.19 s | 27 | 34 | 127.82 | 1.0 / 2.6 |
| Grouped control | 0.19 s | 32 | 41 | 154.14 | 1.0 / 2.2 |
| Three-score loss | 0.19 s | 33 | 35 | 131.58 | 0.8 / 2.4 |

Measured at original dwell, the temporal arm gained 3 clips and lost none vs the grouped control. With short dwell it gained 2 and lost 1. Repeated starts are counted for negatives. The short temporal false starts include 6 left phone calls, 5 safe driving, 5 hair or makeup and 5 photo actions per [author labels](https://sites.google.com/site/benkhalifaanouar1/6-datasets). No independent certification or hardware measurement. Audits under OUT/night-dev/runloss-v1 in audit.json, audit-center.json and short-diagnostic.json. Both training arms used identical split IDs. Max measured export delta below 0.000024. Measured 224 texting tests passed, 8 warnings. Night lint and format passed. Graph updated.

### Next matched trial
Proposed change only — use the maximum over pairs of consecutive scores of their minimum logit margin in the loss, instead of triples, so short false runs incur training loss. Same initialization, augmentations and driver groups. Run against the triple arm at both existing timings. No threshold search. Preserve old models and output under pairloss-v1.

### Pair training result
Rejected. Measured on original full-rate validity and the same 19 grouped development drivers, 38 positives and 266 negatives. At original 0.39 s dwell, pair training hit 22 clips and generated 22 false starts versus 24 and 11 with triple training. At diagnostic 0.19 s dwell, pair training hit 30 clips and generated 67 false starts versus 33 and 35. Measured median/p95 source offsets 27/78 frames and 24/72 frames. At assumed 30 Hz, estimated 82.71 and 251.89 false starts per labeled hour respectively over estimated 0.266 negative hours. Fourteen short false starts occurred on left phone calls. Model hashes, splits, validity and every start checked independently, 1,951 overlapping scores matched. Maximum measured probe logit difference 0.00001944. Files OUT/night-dev/pairloss-v1/audit.json and short-diagnostic.json.

Recommendation — keep the three-score training objective as the development reference. The shorter timing is unsuitable for alerts. Next test a separate cue for phone interaction near the ear versus below the face. Use training drivers exclusively to learn any fusion of visual cues. Start by checking how often the model already scores explicit phone calls or taking a picture above texting on false starts, using frozen outputs for diagnosis only. No threshold optimization on held-out scores.

### Frozen action audit complete
Measured at onset on runloss-v1 CPU ONNX, verified all scores. No competing single action exceeded summed texting probability on any of the 11 original false starts or 24 true first starts. At shorter timing this happened on only 2/35 false starts and 1/33 true first starts. No call or photograph action outranked texting there. Reject a simple competing-class veto. OUT/night-dev/runloss-v1/competitors.json.
Next — separate spatial evidence trial on training drivers, using a local hand/phone cue to disambiguate confusions. Do not rerun completed training or tune on held-out outputs. Prior checkpoint constraints remain.

### Spatial signal screen on training drivers
Measured using only the 15 training drivers of Night fold 0, validated against the fold model hash and exclusions. No other Night drivers or SynDD test accessed. Existing SynDD joint phone heatmap on CPU, with Night square-root grayscale frames at classification ticks and the existing dense face mask. At the prior 0.25 proxy cutoff, one or more phone peaks appeared in 26/30 texting clips, 25/30 calls, 15/15 photo actions and 12/15 safe driving clips. Requiring the peak below the chin left 19/30 texting, 16/30 calls, 9/15 photo and 8/15 safe driving. Measured clip AUROC of peak confidence 0.612 and below-chin peak 0.618 vs all 210 negatives with empty clips assigned zero evidence. The heatmap cannot reliably distinguish these actions in the dashboard view. Do not add it as a mandatory gate.

Measured separate sensitivity check on the same original training split, frozen runloss-v1 fold 0. Blurred either upper or lower half with a Gaussian kernel (diagnostic settings 41 pixels, sigma 10). Mean texting probability averaged equally over 30 texting clips was 0.460 unmodified, 0.042 with upper blur, 0.001 with lower blur. Among 205 negative clips with usable ticks, means were 0.047, 0.023, 0.002. Lower blur reduced the score more on all 30 texting clips but also on 192/205 negatives. The model uses both regions, and blur alone does not localize a phone. This is a training-set perturbation check only. Artifacts OUT/night-dev/spatial-train0.json and occlusion-train0.json store scalar results only. No alert or latency measurement in this screen.

Proposed next experiment — preserve context, train with occasional upper-region blur to discourage reliance on face appearance. Keep the classifier input unchanged at evaluation, fixed timing, same split, same matched runloss control. Never blur the actual face model input. Test both costs in false starts and missed clips.

### Upper-region blur result
Reject the augmentation. On 19 development drivers with 38 positives and 266 negatives, measured full-cadence 23 fresh starts (60.5%) versus 24 without blur, 21 false starts versus 11, median and p95 delays 30 and 84 source frames. Estimated 78.95 false/h and 1.0 and 2.8 s at assumed 30 Hz across 28,727 negative frames (estimated 0.266 h). At the exploratory short setting measured 31/38 versus 33/38 and 51 false starts versus 35, delays 24 and 48 frames. Estimated 191.74 false/h, median 0.8 and p95 1.6 s. Not evidence of independent success. Checked every onset, masks, split provenance, file digests and 1,951 overlapping predictions. Measured maximum export error 0.00001085. See OUT/night-dev/blur-v1/audit.json and short-diagnostic.json.

Training-only mirror feasibility check — measured 1,455 unique SynDD video/action intervals from 32,016 preexisting keyframe samples. Median 24 samples per interval, minimum 1. Gaps within intervals were 0.30, 0.47 or 0.50 s rounded. Three adjacent keyframes are not equivalent to three classification ticks at 5 Hz. Use original train-only streams sampled at the evaluation cadence for any temporal trial. No consumed test access.
