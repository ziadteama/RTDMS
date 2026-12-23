# Fresh mirror-camera experiments

Research only. The live path still suppresses texting. All commands below use the isolated laptop environment. Never run training, crop generation, review, or accuracy evaluation on the Pi. A score alone must never trigger fusion.

## Data boundary

The only image inputs are original licensed public media. The SynDD A1 root must contain subjects, original rear-view MP4s and CSV annotations. Do not point this at a prior experiment folder. The mirror root must contain the [Drive&Act](https://driveandact.com/) inner_mirror.zip and activities.zip (the official activity ZIP renamed locally). No earlier model, cached crops or prior split membership is loaded. Test subjects remain sealed. Do not pool scores from the two datasets.

## Laptop commands

From models/distraction in the isolated worktree, use PowerShell. Requires FFmpeg on PATH. Use the installed training environment only on the laptop.

```powershell
$py = '../../.venv/Scripts/python.exe'
$env:PYTHONPATH = 'src;scripts;../../fusion/src'
$raw = 'D:/rtdms-data/public/syndd/A1'
$pilot = 'D:/rtdms-data/texting-ir-clean/syndd'
$mirror = 'D:/rtdms-data/texting-ir-clean/driveact'
& $py -m pytest (Get-ChildItem tests/test_texting*.py).FullName
& $py scripts/texting_driveact.py $mirror
& $py scripts/texting_fit.py $mirror
& $py scripts/texting_mirror_control.py $mirror --epochs 5
& $py scripts/texting_raw.py $raw $pilot --split train --device cuda
& $py scripts/texting_raw.py $raw $pilot --split val --device cuda
& $py scripts/texting_control.py $pilot --limit 8 --epochs 2
& $py scripts/texting_control.py $pilot --epochs 5
& $py scripts/texting_export.py "$pilot/control"
& $py scripts/texting_diagnostic.py $pilot $raw --device none
```

Check each exit code before proceeding. Avoid overlapping writers. Incomplete crop files have a .part suffix. Repeating a crop command skips matching completed shards. The pilot limit must stay fixed for an existing checkpoint. The separate control and mirror runs resume at completed epochs. Changes to the data or recipe require a fresh output directory.

## What the controls establish

Drive&Act uses the official center-mirror split and groups annotation chunks by file and annotation ID. The original file timestamps must be monotonic. The control samples every thirtieth decoded frame and predicts generic phone interaction against the other known actions. It sees the full letterboxed image. This can exploit posture and identity. It has no verified handset localization.

SynDD uses a fresh deterministic driver partition. Strict matching excludes rows with conflicting filenames, ambiguous drivers and bad intervals. Unlabeled or overlapping ticks never train as negatives. The pilot crops the rightmost 60% and bottom 30% of the mirror image, resized to 256 by 72 grey. This conservative strip can miss high phones. It is a scope probe, not calibrated target geometry. Training uses 2 Hz samples, omitting half a second at interval edges. Both controls start with random weights. Validation counts are TN, FP, FN, TP at argmax. No test tuning.

The diagnostic re-decodes the original validation intervals at 10 Hz. It uses the ONNX classifier, an optimistic face and spatial-support assumption, the time rule and actual fusion decision without actuators. One second of pre-roll is used where possible. No camera gaps are synthesized. Treat the result as a component experiment with independent intervals. It cannot establish real Pi alert rates or deployment readiness.

## Spatial supervision

```powershell
& $py scripts/texting_review.py $mirror --split train
& $py scripts/texting_review.py $mirror --split val
& $py scripts/texting_fit.py $mirror --epochs 1
```

Review uses only existing public images on a local screen. No webcam or recording. Each decision saves immediately to a private JSON file. Q stops. B opens the box selector, then contact and interaction. N confirms absence. U leaves unknown and X marks unusable. Only mark contact where the driver's hand visibly touches the phone. Distinguish inactive holding and calls from visual/manual use. Never infer message content. Keep the original annotation as a separate field. Review ambiguous cases independently before fitting. An unknown region is never a negative label. Reconcile labels before changing a checkpointed training set.

Geometry uses normalized coordinates relative to the square letterbox. Masks exclude unknown labels. Spatial outputs are raw evidence only. scripts/texting_spatial.py alone runs a synthetic gradient smoke test. No production scorer is fitted by this test.

## Runtime boundaries

The candidate worker accepts a valid grey ROI and a validity flag from the producer. It copies one sampled ROI, drops busy frames, rejects stale work by generation and returns a pair. Camera loss still requires a caller watchdog. The caller must reject invalid face and ROI geometry, reset on driver change, and use a common monotonic clock. No production caller or alert change has been made.

A future enablement change requires spatial labels, out-of-fold temporal calibration, public episode tests, a full concurrent cost check and subsequent authorized target-camera validation. No recording is authorized here.


## Provisional Drive&Act location pilot

This experiment uses separate numeric marks in the private mirror folder, pilot-roi/draft.json. They are estimates from visual review, not independently verified ground truth. Never substitute them for train-review.json or val-review.json. No saved contact-sheet images are needed.

Each entry identifies one public video, annotation group, frame, activity and split. The candidate for a phone interaction is the middle sample of its review sequence. Other activities use the middle available sample per video and activity. A null mark means ambiguous, an empty list means no visible phone in this region, and a positive mark contains left, top, right, bottom, contact x and contact y. Half-open pixel bounds refer to the rectangle x=400..1199 and y=480..1023 in the original 1280 by 1024 view after resizing to 256 by 174. The input receives local contrast normalization and two bottom padding rows. This geometry is specific to public mirror data. It must not be presumed valid on the target camera.

Run only from the same isolated module with the environment above. Preserve the original training and calibration artifacts. The first command resumes or returns when its checkpoint is complete. The replay commands reuse complete cached traces for each public validation file.

```powershell
& $py scripts/texting_pilot.py $mirror --epochs 25
& $py scripts/texting_calibrate.py $mirror
& $py scripts/texting_quantize.py $mirror
& $py scripts/texting_mirror_replay.py $mirror --scale 1
& $py scripts/texting_mirror_replay.py $mirror --scale 2
& $py scripts/texting_sensitivity.py $mirror
```

The pilot fits a shared network with only two heatmaps. Contact marks describe visible hand adjacency and cannot establish finger motion or intent. The training objective uses soft centers. After fitting, refresh batch normalization using the training tensor only. Timed evaluation never updates learned weights or running statistics. ONNX checks compare the validation maps on CPU with full-precision CUDA inference. INT8 uses training-only static convolution calibration. It remains a size and parity experiment.

The center hit criterion requires the highest phone peak to lie in the marked box. The contact hit criterion uses a 16-pixel radius. The replay evidence is the geometric mean of the peak phone score and strongest contact in its local neighborhood. For the diagnostic only, the input is assumed usable except for flat crops. No extra support gate, driver pose, availability model or call veto is fitted. This optimistic diagnostic must never drive a buzzer.

Development replay uses every third decoded frame, source timestamps, a half-second dwell and original high/low thresholds of 0.75/0.45. Scale 2 reduces the source to half size then upsamples before the same pipeline. It is a controlled resolution stress test. The secondary threshold sweep is exploratory. Every occurrence of a new fusion onset counts once, only inside a known label interval. State continues through gaps between activities. Prior alarms cannot earn a hit on the next event. Unknown time is excluded from the negative exposure denominator. The sites of false onsets are recorded by activity in scores.json. Delete no source data. Use a new cache namespace if changing inference preprocessing or sampling.

## Context readout experiment

The new classifier reuses the spatial pilot trained in this worktree. It adds a regularized logistic readout over 134 descriptors from the existing feature maps and local evidence. It does not add a second image pass. Only the numeric feature arrays and labels are cached on the laptop. This experiment is development-only and specific to the original Drive&Act mirror geometry.

From the isolated module in the laptop environment above, after the provisional pilot and its calibration, use these commands.

```powershell
& $py scripts/texting_features.py $mirror
& $py scripts/texting_context.py $mirror train
& $py scripts/texting_context.py $mirror evaluate
& $py scripts/texting_context_export.py $mirror
& $py scripts/texting_context_replay.py $mirror
```

Completed feature files skip on matching fingerprints. The encoder is frozen. Grouped folds choose the added classifier's regularization and initial cutoff using training subjects only. The encoder had already seen those training people, so this is not end-to-end out-of-fold evaluation. The original validation people remain separate. Test participants are excluded. Activity intervals supply weak labels, with unlabeled spans excluded. Changing weights, data or camera preprocessing requires regenerating features and rechecking the export.

The export manifest records the original training-derived cutoff. The alternative probe in src/rtdms_distraction/texting_context.py uses an exploratory development cutoff of 0.825, release threshold of 0.495, minimum localized evidence of 0.25, and half-second dwell. This setting came from a validation sweep. It is not an unbiased test result. The shared ONNX graph outputs an interaction score followed by support. Only the probe applies the exploratory threshold. Do not deploy this file or switch on the old hybrid path.

For offline inspection, ContextProbe.step accepts a monotonic timestamp in seconds, a grey uint8 array of the exact 544 by 800 public mirror crop, and a native Python boolean for upstream validity. Invalid input returns false and null. The probe is synchronous. Public replay assumes a valid face and uses an actuator-free fusion decision. The actual Pi needs a camera-specific ROI, proper upstream validity and nonblocking scheduling. Keep the detector disabled.

The original validation replay from FFmpeg-derived features uses a different greyscale conversion from the direct OpenCV ONNX replay. Use context/onnx-replay.json for the latter. The comparison uses only labeled spans. Short, partly hidden or already ongoing behaviors remain in the denominator.
