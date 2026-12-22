
# Texting and body pose

## Decision
Reuse the existing upper-body estimator in shadow mode. A wrist trajectory may narrow the search for a phone. A skeleton does not identify what the hand holds, finger interaction or eye state. A single skeleton in view may belong to a passenger. Require a stable driver-seat association anchored by a prior verified driver and reject ambiguous tracks. Avoid reusing the highest-confidence fallback for driver identity. Keep face loss or invalid camera input false/null and reset dwell. Only fusion decides alerts. No live code changed.

Reviewed pi/src/rtdms_pi/sources.py and models/distraction/scripts/{stream,hybrid,held_live}.py. Camera args disable texting. The Pi withholds the phone report when face visibility fails. Camera processing and pose can continue. Drinking has a mouth fallback. Do not infer that all models stopped from the missing report.

## Measured laptop diagnostic
[Public Night IR2 dashboard source](https://sites.google.com/site/benkhalifaanouar1/6-datasets). Measured 19 drivers, 304 clips, 5,544 pose samples at 5 Hz aligned to the existing 15 Hz dense face mask. Of 2,558 invalid face samples, 1,637 had a single detected person, both shoulders and at least one same-side elbow and wrist. Restricting to invalid samples after an earlier valid face in the same clip leaves 1,028/1,596 (64.4%) with at least one arm and 431/1,596 (27.0%) with both. This is joint availability only. No joint annotations or guaranteed identity. No independent performance claim.

Measured laptop CPU ONNX pose median 11.25 ms and p95 14.96 ms under concurrent load. Windows blocked NCNN so the local YOLO26n-pose weights were exported for this probe. Pi throughput and NCNN agreement remain unverified. Preserve the required 15 fps face rate under concurrent load. No local recordings.

## Reproduction and selection rule
Data folder D:/rtdms-data/texting-ir-clean/syndd-wide/pose-probe. night-counts.json fields are face valid, people, both shoulders, complete arm count, wrist count, driver, action, dense index and elapsed ms. To exclude startup require any earlier true flag in night-dev/dense-valid.json for the same driver and action. Design settings are one person above 0.30 confidence, joint score at least 0.5, shoulder width at least 12 pixels, border exclusion.

SynDD mirror is grayscale proxy data. Measured 94 training and 20 validation videos with disjoint drivers. Use models/distraction under RTDMS-texting. Set PYTHONPATH to src;scripts;../../fusion/src. In .venv-eval run scripts/texting_pose_collect.py only for missing shards once existing jobs stop. No frames persisted. In .venv run scripts/texting_pose_trial.py train. In .venv-eval run scripts/texting_pose_trial.py replay. Check paired.json. The watcher handles these last steps automatically.

Design settings fixed before comparison. Train a 13-input arm classifier on training geometry, comparing the cached image baseline, valid arms alone and geometric mean where arms exist with image fallback. Threshold 0.25, low 0.15, dwell 0.39 s. Replay continuously, credit new starts only for both positives and labeled negatives. Compare recall, false starts per labeled negative hour, availability, median and p95 hit delay. Reject if false starts increase or recall falls. Repeated validation cannot establish the requested independent 80% goal. Never reopen consumed test. If rejected, use the mirror sampler for the planned matched temporal-loss experiment in [[Texting Driver Mining]].

Measured preliminary face-mask-only baseline 25/40 fresh starts, 80 false starts over 0.9144 labeled negative hours (87.5/h), median 1.2 s, p95 12.6 s. Use paired.json for final comparison since it also checks contrast. Measured 244 tests passed, 8 warnings. Synthetic ONNX parity max absolute error 1.79e-7. No deployment.

## Single-driver phone evidence trial

Scope updated by user. Ignore passengers. In the RTDMS-texting worktree run scripts/texting_grip.py then scripts/texting_grip_eval.py with the evaluation environment above only after checking current jobs. Collection resumes missing files. Existing phone-v1 detector boxes are normalized over the same grayscale crop as pose. Experimental settings use phone score at least 0.15 to request keypoints, wrist-to-box distance up to 0.30 shoulder widths on either side, threshold 0.25 and dwell 0.39 s. Missing geometry on a candidate means unavailable. Face invalidity resets state. No images saved. Proximity cannot prove a grip, especially near a mounted phone.

Measured preliminary control with face mask only — 25/40 call and 14/40 texting intervals had fresh starts, 30 other-action starts over 0.78389 labeled hours, median 0.8 s and p95 8.8 s on hits. Final paired comparison also checks contrast. Labels describe actions only. Require explicit phone holding and release labels to verify actual recall and false starts. No Pi or independent validation claim.

## Evidence audit for single-driver grip
Measured on public annotation metadata only. [HICO-DET training annotations](https://github.com/fredzzhang/hicodet/blob/main/instances_train2015.json) have 538 explicit person-holds-cell-phone pairs in 471 images, but just one cell-phone no-interaction pair. Pair boxes are indexed locally in grip-v1/label-audit.json. These general photographs lack mirror IR timing. No images fetched. Do not turn the absence of a hold annotation into a negative.

[Drive&Act](https://driveandact.com/) inner mirror object level split 0 training CSV, deduplicated on file and annotation ID, has 10 participants with phone annotations. Measured 84 interactions, 53 placements or movements, 50 retractions and 49 reaches. These are candidates for an independent manual possession audit of approved public footage. No event boundary certifies grip or release. [Example annotation scheme](https://vwu.ai/resources/driver-distraction-dataset-annotation.html) distinguishes resting, reaching, lifting and holding. No example media downloaded. Use unknown for obscured transitions. A negative requires evidence of an empty hand or clearly unsupported phone, including mounted or resting devices. Keep held-out drivers separate from development.

### Measured grip-v1 comparison
Verified cached replay exactly against action-proxy.json and separately recounted fresh starts. SynDD development only, 10 drivers, 20 mirror videos, 80 call/text intervals and 14,110 ticks of labeled other actions (0.78389 hours). All figures below are measured. These proxy labels cannot establish possession.

| Rule | Calls | Texting | Fresh recall | Other-action starts | Starts/h | Median / p95 hit latency |
|---|---|---|---|---|---|---|
| Phone | 25/40 | 14/40 | 39/80 (48.75%) | 30 | 38.27 | 0.8 / 8.8 s |
| Phone near wrist | 20/40 | 9/40 | 29/80 (36.25%) | 12 | 15.31 | 1.4 / 10.2 s |

Reject mandatory wrist proximity. On validation video indices 9 and 18 the pose geometry was unavailable for every one of 120 and 375 eligible candidates respectively. Index 4 returned usable geometry only twice in 1,562 candidates. Diagnose missing shoulders, missing wrist and person-count rejection separately before relying on this estimator. Prioritize a phone-centered visual grip verifier with optional pose context. Never convert absent pose into a held prediction. No deployment.

## Skeleton retained alongside the phone detector
The user explicitly wants upper-body skeleton tracking included. Use visible shoulders and either wrist as supporting evidence. Missing joints leave the phone score unchanged. Never require fingers, never let pose alone create a phone detection. Keep fusion ownership, face-invalid false/null, single-driver scope. Live code unchanged. The pose probe is framewise and does not establish identity or persistent tracks.

Measured SynDD development proxy at the same settings as grip-v1. Optional pose yielded 40/80 fresh action intervals, 25/40 calls and 15/40 texting. There were 32 starts over 0.78389 other-action hours (40.82/h). Median hit latency 0.8 s, p95 6.6 s. Phone alone scored 39/80 with 30 starts. The experimental 1.25 near and 0.75 far multipliers trade a small gain for more false starts. No evidence yet for adopting these weights. Old action-proxy.json preserved. New optional-pose.json in grip-v1.

## Held-object classifier
Training data sources are [V-COCO](https://github.com/s-gupta/v-coco), [converted trainval relations](https://github.com/fredzzhang/vcoco) and [COCO annotations](https://s3.amazonaws.com/images.cocodataset.org/annotations/annotations_trainval2014.zip). Research only. License IDs 1, 2, 4, 5, source references and credits kept per image in direct-v1/pairs.json. No stored image crops. Includes explicit holds with boxes at least 12 px on both sides. All figures are measured except design settings. Unknown status objects excluded. Held phone 205, book 56, cup 43, remote 40, bottle 16. Additional 632 unverified phone boxes without a person annotation excluded from training and scoring. No mounted/resting labels assumed.

Experimental design uses grayscale crops twice the object extent, 160 px, frozen MobileNetV3 Small and a linear classifier, grouped by source filename. Measured 283 training and 77 validation objects. Exported ONNX independently rescored all 70 validation images on laptop CPU, reproducing 36/45 held phones and 5/32 other held objects incorrectly flagged. The 80% still-object recall does not verify the independent driver-event target. Ground-truth boxes simplify the task. Missing negatives are mounted and resting phones.

Scripts in RTDMS-texting/models/distraction, PYTHONPATH as above. Run texting_hold_index.py then texting_held_fit.py in .venv only for a new fit, then texting_held_replay.py with .venv-eval. Offline replay keeps cached phone evidence with optional skeleton context. Experimental context multiplier 0.5 plus classifier score only for phone candidates. Missing required context suppresses that branch. Both controls must match grip-v1/optional-pose.json. Store scores only under syndd-wide/direct-v1. Classifier is a laptop prototype and still needs all-model Pi profiling.
