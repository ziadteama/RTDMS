# RTDMS | Texting detection decision

## Questions that change the decision

| Question | Working assumption and consequence |
|---|---|
| Must this distinguish composing messages from reading, scrolling or tapping maps? What about a mounted phone or a speaker call? | Detect sustained visual/manual use of a handheld phone away from the ear. Reading counts with visible attention. Exclude mounted use, idle holding and identifiable calls. Report writing separately where verified. If literal composition is required, do not ship this proxy. |
| Can the driver-side view contain the hands, wheel rim, console-side hand and upper lap while the face is valid? Can the single reader expose its native grey buffer cheaply? | Unknown. Start with the working view. Compare a native crop only if already available. If the interaction is hidden, no camera-only design can reliably recover it. |
| What marks edge, blur, stale face, stream loss and driver change? Is calibrated pose available at exposure time? | Reuse the project validity rules and monotonic capture clock. Missing required validity means unavailable. Pose can be missing on an otherwise valid face. |
| What constitutes an alert episode, what delay does fusion add, and how many nuisance alerts are acceptable? | Count actual fusion texting rising edges. Treat persistence and processing delay separately. Use a provisional nuisance budget below. If fusion consumes the time allowance, revisit scheduling before training further. |
| May we process existing licensed research videos locally and label them? Which previous tests influenced development? | Assume yes for existing datasets only. No new capture. Quarantine old test material as regression data. If existing media are forbidden too, only synthetic plumbing and load tests remain feasible. |
| What are the actual reader, fusion, deployment and test entry points? Is there a full-load baseline? | Unknown. Map them before editing. No repository files beyond the supplied brief were used. An already overloaded baseline blocks integration. |

**Evidence key throughout both documents.** M means measured by the team in the [supplied brief](../models/distraction/docs/TEXTING_RESEARCH_BRIEF.md). C means cited, including C-brief for requirements, history and team estimates, and C-data for reproducible counts from linked metadata. E means my estimate, proposed setting, or arithmetic scenario. A heading or row tag covers all quantities in that scope unless overridden. Names, identifiers, numbering and file paths are labels.

## Research and data decision

**Start with the camera match.** [Drive&Act downloads](https://driveandact.com/) explicitly list center-mirror NIR, activities and research-only use. The [paper](https://openaccess.thecvf.com/content_ICCV_2019/papers/Martin_DriveAct_A_Multi-Modal_Dataset_for_Fine-Grained_Driver_Behavior_Recognition_in_Autonomous_Vehicles_ICCV_2019_paper.pdf) describes scripted tasks including automated driving. Expect different steering, attention, optics and phone scale. Do not train on another simultaneous view and test on this one.

I inspected the [official activity archive](https://driveandact.com/dataset/iccv_activities_3s.zip) only. In `inner_mirror/midlevel.chunks_90`, group by file and annotation ID. [Reproduce the audit](Texting%20Audit.py).

| C-data, official split 0 | Drivers in partition | interacting_with_phone chunks | Distinct interaction annotations | talking_on_phone annotations |
|---|---:|---:|---:|---:|
| Train | 10 | 323 | 56 | 25 |
| Validation | 2 | 65 | 15 | 4 |
| Test | 3 | 83 | 19 | 6 |
| All | 15 | 471 | 90 | 35 |

These are annotation groups, **not verified texting events**. The midlevel file separates calls and has an unrelated `writing` class. It provides no phone boxes or precise typing labels. The object file gives semantic locations. Check each boundary against licensed video on the laptop. Never count chunks as independent trials. Even perfect classification of the generic label would leave the requested behavior uncertain.

| Other source | Decision under these constraints |
|---|---|
| [100-Driver](https://100-driver.github.io/) and [paper, collection and classes](https://iris.unitn.it/bitstream/11572/385589/1/100-Driver_A_Large-Scale_Diverse_Dataset_for_Distracted_Driver_Classification.pdf) | Request under university license. Night NIR, both texting hands, calls, diverse cars and viewpoints. Best supplement for supervised localization after adding boxes. Day RGB confounds modality with time. Use images for pretraining and cross-view tests only. |
| [3MDAD Night](https://sites.google.com/view/ihsen-alouani/datasets) and [action taxonomy](https://www.scribd.com/document/790859855/1-s2-0-S0923596520301387-main-jsjananq) | Real in-car IR from front and side. Check writing-message labels, timestamps, night subset and permitted use before reserving as external test. Ignore depth. Research license restricts redistribution and derivatives. |
| [AI City available releases](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/), [track](https://www.aicitychallenge.org/2024-challenge-tracks/), [temporal methods](https://openaccess.thecvf.com/content/CVPR2024W/AICity/papers/Nguyen_Multi-View_Spatial-Temporal_Learning_for_Understanding_Unusual_Behaviors_in_Untrimmed_Naturalistic_CVPRW_2024_paper.pdf) | Use available Track 3 videos after verifying actual timestamps and texting labels. Single closest view converted to grey for external timing and confusers. Staged behavior and different imaging. No multi-view inference. |
| [DMD overview](https://dmd.vicomtech.org/) vs [maintainer revision](https://github.com/Vicomtech/DMD-Driver-Monitoring-Dataset) | C, 2026 revision removes IR, depth and simulator. Real-car RGB only, subject restrictions. Skip by default despite useful action names. |
| [AUC agreement](https://heshameraqi.github.io/data/auc.distracted.driver.dataset/Distracted_Driver_Dataset_V2_License_Agreement.pdf) and [State Farm](https://www.kaggle.com/competitions/state-farm-distracted-driver-detection/data) | Optional posture and confusion examples if licensed. Still images lack continuous negatives and onset timing. Grey conversion cannot recreate IR reflectance. Avoid competition data with unresolved rights. |

**Method evidence.** [Naturalistic glance research](https://www.sciencedirect.com/science/article/pii/S1369847814001211) motivates attention context. Downward gaze also fits controls and mirrors. [Phone and wheel-hand detection](https://openaccess.thecvf.com/content_cvpr_2016_workshops/w3/papers/Le_Multiple_Scale_Faster-RCNN_CVPR_2016_paper.pdf) motivates localization. A visible device alone includes idle and mounted phones. [Objects as Points](https://arxiv.org/abs/1904.07850) suggests a compact center heatmap. [Online temporal shift](https://openaccess.thecvf.com/content_ICCV_2019/papers/Lin_TSM_Temporal_Shift_Module_for_Efficient_Video_Understanding_ICCV_2019_paper.pdf) offers causal motion context, with more state and sequence data. None establishes performance on this installation.

Full hand skeletons can disappear behind the wheel. Optical flow confuses steering with thumb motion. Heavy video ensembles and multi-view systems require extra compute or unavailable inputs. Screen OCR cannot see a screen facing the driver. Phone telemetry misses other devices and cannot identify the user. Keep head-down detection independent.

## Ranked candidates and Pi arithmetic

C-brief constraints are CPU only, face ≥15 fps, proposed extra ≤10 CPU-ms per camera frame and ≤100 MB RAM. M working rate ≈30 fps. M landmarks took 4.4 ms. C-brief estimates for classification and conditional call checks are 6 and 5 ms. Their timing scopes and threading are unknown. Adding these cannot predict face throughput.

**E for all candidate numbers.** Single inference thread, latest-only scheduling. CPU-ms means summed thread CPU time. Each row budgets 0.2 ms per camera tick for validation and state. Other terms are per sampled tick, in order crop, network, decode/features. Planning allowances only. [NCNN board data](https://github.com/nihui/ncnn-small-board) cite 11.32 ms for another MobileNet on Pi 5B using all big cores (C). That is neither this graph nor single-thread CPU time. The team's classifier estimate gives only a scale reference. Price the larger dense head conservatively and benchmark before labeling at scale.

| Rank and inputs | Model and labels | E incremental CPU-ms per camera frame | Main failure |
|---|---|---|---|
| A. Driver work area, optional pose, recent evidence | MobileNetV3-Small at 256 square, shared phone, hand-contact and action maps, causal logistic regression. Needs centers, boxes, contact and intervals. | 0.2 + (1 + 14 + 1) × 10/30 = **5.53** | Tiny, obscured or edge-distorted device. Mounted phone near hand. Most annotation work. |
| B. Same area and pose | Grey MobileNetV3-Small at 224 square, multitask interaction, call and other logits plus causal smoothing. Needs action intervals only. | 0.2 + (0.8 + 7 + 0.2) × 10/30 = **2.87** | Learns seat, head or arm posture. Weak evidence against sitting false positives. |
| C. Same area, cached features | Online temporal-shift MobileNetV2 at 224 square. Needs ordered clips, dense boundaries and varied negatives. | 0.2 + (1 + 21 + 2) × 8/30 = **6.60** | Motion aliasing, stopped reading, variable sample gaps, cache resets and export complexity. |
| D. Existing yaw, pitch, gaze deviations and call score | Causal logistic baseline on pose traces and intervals. No new image net. | 0.2 + 0.1 × 30/30 = **0.30** | Cannot identify a phone. Use as a diagnostic control only. |

E sensitivity for A at the assumed rate gives (10 − 0.2) × 30/10 = 29.4 CPU-ms available per sample. Doubling the network term gives 0.2 + 30 × 10/30 = 10.2, over budget. Try 8 Hz, yielding 8.2, then repeat latency tests. Cap work by actual camera rate too. E RAM envelope for A is 8 MB weights + 50 MB activation/workspace + 8 MB input buffers + 20 MB bindings/allocator = 86 MB. This is a budget allocation. Reject if measured growth exceeds the cap. No separate full Python process assumed.

## Recommendation and feasibility gate

**Build A as an offline challenger to B. Keep live texting off.** One network searches the whole driver work area and scores interaction at the same location. The temporal scorer can use a partially occluded phone without requiring a second classifier to pass. Require recent localized phone/contact support for onset. Pose alone cannot trigger. B is cheaper and must win if it matches A on held-out recall, nuisance rate and latency with better cost. C needs more independent sequences. D duplicates the existing safety signal.

M prior sitting test gave 34/50 call predictions, not a measured texting false-alarm rate. M fixed-square validation caught 18/41 texting clips. The redesign targets both failures with direct mirror NIR, explicit negative scenes, overlapping phone and hand evidence, and no fixed chin gate. Compare against historical models only if weights and exact protocols survive.

M working view 640×480 from 1296×972, face about 50 px at 1.5 m, detected on 11/60 frames in one test. C-brief lens 160°, unrectified. E illustration at equal distance, assuming 15 cm face width and 7 cm phone width, gives 50 × 7/15 ≈ 23 px face-on. A 400 px wide ROI at 256 gives ≈15 px or under 4 stride-4 cells. Tilt, blur and fingers can erase these. A native crop preserves sampling detail before resize but cannot restore hidden surfaces or guarantee more final pixels.

Use a fixed, configurable driver-side polygon in unmirrored camera coordinates enclosing lower chest, both forearms, wheel, center reach and lap. Anchor from cabin geometry, never recenter tightly on the face. Preserve aspect ratio. Exclude passenger regions. Require a visible phone edge/body in hand and evidence of manipulation or sustained attention. No need to read text. A clear empty region is valid negative evidence. Missing region, severe occlusion or unusable face means unavailable.

**Residual risk is high and unquantified.** E diagnostic upper bound is the fraction of positive clips with any valid evidence window long enough to fire under the chosen rules, even with an oracle classifier. Compute this on public footage before scaling training. If below target, stop claims and report the bottleneck. The brief's frame sample cannot estimate that clip bound. If the same failures persist, the face gate alone may make the goal unreachable. No permitted Pi check establishes visibility or target-domain accuracy.

## Training, export and evaluation

All tunable numbers below are E. Project targets are C-brief. Run on the Windows RTX 4060 laptop (C-brief) except the cost check.

**Data.** Register permission, checksum, source, subject, session, vehicle, camera, modality, clock and split. Restrict media to approved local storage, disable uploads, experiment trackers and image logging. No saved face crops, embeddings or extra video copies. Use official Drive&Act split 0. Keep every related run and view together. Check reused clips across sources. Reserve external datasets or disjoint people before sampling. Do not tune on external tests.

Review existing streams locally. Label visible use start/end, task start if independently known, phone box, contact point, action, occlusion, phone width, hand side and face/ROI usability. Mark unknown explicitly. Include known positives even when hidden. Independently double-review ambiguous events and adjudicate before scoring. Keep verified composing, broader interaction and unclear intent separate. Label clean negative hours continuously, including sitting, gauges, console taps, lap reaches, wallet, cup, food, gear lever, ear calls, idle phone, passenger and mounted devices. Report missing categories.

Start with 2 Hz sparse labels plus boundaries and confusing changes, then densify selected training errors. Validate localization on a small driver-disjoint pilot first. Compare source resolution, simulated target scale and distorted edges. Measure handset recall by width and false detections on empty hands. Use train-only hard negatives. Simulate blur, compression, clipping, IR hotspots, gain noise, small camera shifts and radial distortion consistently through each sequence. No color cues or horizontal flipping. Derive geometry ranges from existing non-person calibration if available. Treat simulations as stress tests.

**Fit.** Use [torchvision MobileNetV3-Small](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.mobilenet_v3_small.html) pretrained weights subject to permission. Replicate grey into 3 channels, use the same scalar scaling everywhere, and fine-tune the stem. Fuse stride 4, 8 and 16 taps with 32-channel lateral projections, nearest resize and addition. Output stride 4 maps for phone center, contacting hand, local interaction, plus phone width and height. Pool a separate view-quality logit for severe obstruction. Use focal heatmap loss, L1 size on known centers and masked binary cross entropy for action and quality. Never supervise missing boxes as background. Train on visible centers and explicit empty scenes. Use weak interval labels only for B or the temporal stage.

Start AdamW at 0.0003, batch 16 with mixed precision, halve on memory pressure, up to 25 epochs. Warm up heads for 2 epochs, then unfreeze. Balance by person and action. Stop on driver-held-out validation, compare B on identical examples. Decode peaks and score contact within an expanded phone box. Track nearby peaks by overlap, reset on unrelated jumps. Fit regularized logistic regression on out-of-fold training sequences with current and trailing 0.6 s peak confidence, contact, action, displacement, attention deviation from the calibrated road pose, missing flags and ear-call evidence. Use no future frames. Include frontal texting in training. Downweight calls softly. Test removal of attention and of the spatial heads. Use validation for thresholds and persistence, never the test split. Treat the sigmoid as a raw score.

**Export.** Freeze eval mode and static shape. Export via [PNNX](https://github.com/Tencent/ncnn/blob/master/tools/pnnx/README.md) to NCNN FP32 first. Keep decoding and logistic weights in versioned Python/JSON. Validate tensor names, grey order, scale, padding and pixel mapping. Follow [NCNN calibration](https://github.com/Tencent/ncnn/wiki/quantized-int8-inference) using representative training-only NIR and hard negatives, same preprocessing, then ncnn2int8. Use in-memory calibration or approved temporary nonbiometric masked crops only. Inspect actual quantized layers. Keep sensitive heads floating if needed. Compare laptop PyTorch, NCNN float and quantized outputs on fixed synthetic and licensed validation samples. E float max score error ≤0.001, INT8 recall loss ≤2 percentage points and no nuisance-budget breach. Recheck temporal behavior after export. Fall back to float only if cost passes. Ship just the selected graph, checksum, preprocessing, coefficients, timing and schema. No training imports on Pi.

### Per-frame contract

E starting values below. Use seconds and capture timestamps. Single worker, overwrite queued frame, bounded buffer lifetime. Quality is internal or the existing side channel. Return exactly the requested pair. A skipped tick may reuse a fresh score on valid input. It never extends evidence. If the caller requires a score only on sampled frames, agree the hold semantics with fusion before enabling.

```python
# Conceptual pseudocode. reset() also invalidates outstanding jobs by generation.
def step(frame, face, t):
    try:
        if lost_or_stale(frame, t) or not valid_face_interior(face):
            return reset_and_return(False, None)
        if discontinuity_or_driver_change(t) or not usable_roi(frame):
            return reset_and_return(False, None)
        result = take_completed_for_current_generation()
        if result is not None:
            if result.failed or not result.quality or not finite(result):
                return reset_and_return(False, None)
            s = result.capture_time
            if not (0 <= t - s <= 0.25) or (last_sample is not None and s <= last_sample):
                return reset_and_return(False, None)
            if last_sample is not None and s - last_sample > 0.25:
                clear_history_and_latch()
            p = score_from_causal_history_and_sample(result)
            if not finite_probability(p):
                return reset_and_return(False, None)
            # Require spatial support at onset and refresh it during the run.
            if not nearby_joint_evidence_within(0.20, result):
                clear_latch_and_run()
            elif not latched:
                update_unbroken_high_run(p >= 0.75, s)
                latched = high_run_seconds() >= 0.50
            elif p < 0.45:
                clear_latch_and_run()
            last_sample, last_score = s, p
        if last_sample is not None and t - last_sample > 0.25:
            return reset_and_return(False, None)
        if due(t):
            submit_latest_nonblocking(roi(frame), pose_snapshot(face), t, generation)
        if no_sample_yet():
            return False, None
        return bool(latched), float(last_score)
    except Exception:
        count_failure_without_pixels()
        return reset_and_return(False, None)
```

Use an explicit uninitialized sample sentinel and guard comparisons on first completion. Validate clock before subtraction. Camera-loss watchdog must emit unavailable even without a frame callback. Clear expired work before scheduling replacements. Keep existing eye and call behavior independent.

### Decision tests

* Replay full public timelines chronologically on the laptop through the actual face validity, scheduler, exported model and fusion with actuators replaced by a sink. Simulate measured aggregate inference delays and drops. Also run an oracle-valid diagnostic. If face or fusion cannot be replayed, label results component-only. Count no drowsiness or generic look-away alerts as texting.
* Freeze event boundaries and threshold policy beforehand. Define one positive clip per labeled episode with preceding context. Match the first new fusion texting onset inside the episode, once only. Pre-existing alerts fail. Recall = hit clips / all known positive clips, including unavailable and short clips. Publish hit counts, availability, misses, valid-window ceiling, strict and proxy cohorts and per-driver breakdowns. Exclude genuinely unknown labels and report their duration.
* False alarms/hour = new wrong fusion texting episodes / elapsed hours on verified negative clips. Count every reactivation, count active-at-start once for independently started clips, preserve state across contiguous chunks. Also report valid hours, alarms per valid hour and total alarm duration. No exposure means undefined. Stratify by nuisance activity, view, lighting, handedness, device size and visibility.
* Latency = fusion onset minus annotated behavior start. Report median, p95, within-deadline share of **all** positives and misses separately. Also measure sustained-threshold-to-alert and capture-to-fusion processing delay. E scheduling example at 10 Hz gives ≤100 ms sampling wait + 500 ms dwell + 100 ms inference, publication and fusion allowance = 700 ms assuming uninterrupted support. This is a design scenario. Measure real queueing. If the system limit includes dwell, this setting fails it.
* C-brief targets ≥85% recall, aim ≥90%, within 1 s of sustained detection and system latency <500 ms. E additionally target ≥85% of positive clips alerted within 1 s of onset, and ≤0.1 false alarms/hour pending team approval. Report driver-cluster bootstrap 95% intervals and raw per-person results. E even 17/19 = 89.5% on hypothetical confirmed events would be fragile. E with zero false alarms, a one-sided 95% homogeneous Poisson upper rate is −ln(0.05)/hours, requiring about 30 representative negative hours for 0.1/h. Clustering makes this optimistic. Insufficient exposure means inconclusive.
* Compare A and B at the same validation nuisance budget, plus pose-only and no-pose controls. Lock the winner before testing. If neither passes, leave off. Public success supports feasibility only.

**Pi protocol.** Run the normal full stack including stream, HTTP, Bluetooth, fusion, face, classification and conditional checks. Use existing nonrecording operation or in-memory synthetic frames and test hooks to force all branches busy. No second reader, image sinks, stream clients saving media, swaps of image buffers to disk, debug dumps, biometric logs, probabilities, detections or accuracy checks. Disable physical alerts during the harness. Measure only timing/throughput, CPU, memory and temperature. E matched baseline and loaded runs after 5 min warmup for 30 min each, repeat under conditional call load. Keep cooling, clocks, thread settings and service traffic comparable. Time actual face completions, not camera ticks. Report minimum rolling 1 s face throughput, pipeline and worker p50/p95/max wall delays, aggregate CPU utilization, process-tree CPU-time delta per camera tick, peak proportional memory delta and temperature trend. Check worker CPU separately so displaced face work cannot mask cost. C-brief fail below 15 face fps or at ≥500 ms processing delay. Use C-brief proposed 10 CPU-ms and 100 MB as caps. Investigate thermal slowdown. Synthetic forced-load results certify only that workload.

## Build plan

Use [Astra and Cursor sessions](Texting%20Build.md), including the separate recording-blocked list.

## Ranked risks and remaining decisions

| Priority | Risk | Decision or mitigation |
|---|---|---|
| Critical | Hands or device hidden, face gate often invalid | Estimate oracle coverage first. Target coverage remains unknown. Never infer phone use from gaze alone. |
| Critical | Definition mismatch | Approve proxy or require verified composing. Literal app purpose can remain unknowable even with better footage. |
| High | Mirror NIR differs in illumination, phone scale, pose and lens | Hold out drivers and sources, stress scale, keep live alerts disabled. |
| High | Rare false alarms and tiny independent test population | Agree nuisance budget and collect sufficient approved existing negative exposure. Report inconclusive results honestly. |
| High | Timing and resource contention | Resolve fusion delay and clock semantics. Reject face slowdown, stale reuse and RAM overflow. |
| Medium | Dataset rights, missing timestamps, weak labels | Verify license, exact release and chronology before training. Restrict weights to approved use. |
| Medium | INT8 removes weak small-object peaks | Check by width and contact, retain float layers or stop. |



