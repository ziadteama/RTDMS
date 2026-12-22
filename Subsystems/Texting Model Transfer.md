# Phone in hand — external model trials and research

**Decision** Keep RTDMS's existing upper-body pose in parallel. Give priority to a small phone detector trained on our permitted public cabin images and a separate check for whether the visible phone is supported by a hand. Use UPT to propose training examples on the laptop if its weights pass review. None of the downloaded models passed a direct replacement test. Do not ship the current score multipliers.

The outcome is visible possession in either hand, including at the ear or while facing ahead. A supported phone on a mount or lying on a seat is negative. Ambiguous grip or loss of required input is unknown. Preserve face-invalid false/null and fusion ownership. A wrist alone cannot establish possession. Passenger handling is outside this trial.

Numbers in results are local measurements or calculations from measurements. Model names, file paths and activity IDs are identifiers. Settings are design choices. Published figures are labeled by source. The 80% fresh event recall target and 15 fps face minimum are user requirements. No Pi measurements in this note.

## What real systems reveal

- [FHWA's naturalistic driving research, printed pages 4–5](https://highways.dot.gov/sites/fhwa.dot.gov/files/FHWA-HRT-24-078.pdf#page=10) is the closest match to the camera geometry. Researchers used HRNet to find the person and estimate joints. The mirror position obscured the left wrist and elbow more often than the right shoulder and elbow. The plotted recall is for keypoints grouped by activity. It cannot substantiate phone event recall. Use the better-observed arm when available and retain a full driver view when the pose is weak.
- [Motive's deployed AI dashcam](https://helpcenter.gomotive.com/hc/en-us/articles/6175145148061-Mobile-Device-Usage-Events) covers near-face, in-hand and lap cases. It documents scenarios without disclosing model internals. A phone resting in the lap must remain a separate negative under our narrower target.
- [DAOS and AOR-Net](https://arxiv.org/abs/2601.11990) use action and object information together in a multimodal cabin dataset. Borrow the idea of selecting the relevant object for each action. Use the same phone evidence across calls, passive holding and typing. I did not verify a downloadable Pi-ready checkpoint.
- [AI City driving-action solution](https://github.com/IceIce1ce/aicity_2024_driving_action) includes VideoMAE training. [Drive&Act distillation project](https://github.com/calvintanama/qd-driver-activity-reco) links MobileNet3D and RGB I3D models and training configurations for teacher-to-student transfer. These are action-recognition resources. If temporal motion proves necessary, use the offline model to guide a small student. Live inference must use present and past observations only.

## Which artifacts to use

| Candidate | What it gives us | Decision |
|---|---|---|
| [UPT, HICO-DET and V-COCO checkpoints](https://github.com/fredzzhang/upt) | Person-object pairs and actions including holding. Intersect hold with the cell phone category for the same object. | First choice for an offline annotation assistant. Check crops manually for occlusion and hand contact. Never accept predictions as independent truth. Unverified on local IR. |
| [100 Days of Hands detector](https://github.com/ddshan/hand_object_detector) and [paper](https://cs.nyu.edu/~fouhey/2020/100DOH/hands.pdf) | A pretrained hand/contact and associated object detector. It can localize a hand interacting with a portable object without requiring every fingertip. | Second offline option. Requires matching the associated object with a phone detector. A cup also qualifies as a portable object. |
| [Arm YOLO26n INT8](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | Downloadable ONNX, generic COCO phone boxes. | Tested. Keep as a speed reference. Train from the corresponding upstream trainable weights before export. Blind reuse misses many phones. |
| [RISEF YOLO11s classifier](https://huggingface.co/RISEF/yolov11s-driver-phone) | Downloadable ONNX, RGB driver crop, calling and texting merged into phone use. | Tested and rejected unchanged on our IR development view. |
| [maco018 YOLO26 classifiers](https://huggingface.co/maco018/in-car-distraction-yolo26) | State Farm classifier with a stated subject-disjoint split, including a nano variant. | Useful baseline protocol. Only PyTorch weights listed when checked. No explicit grip or resting labels. No untrusted pickle loaded. |
| [IndUSV phone detector](https://huggingface.co/IndUSV/yolov8n-mobile-phone) | Small phone detector weights. | Secondary option for box transfer after provenance review and safe export. Cannot establish a grip by itself. |

RISEF, Arm and maco018 list AGPL-3.0. Check each model's terms and underlying dataset terms before redistribution. Code licenses alone do not establish checkpoint or media permissions. All tests stayed local.

## Direct tests using exported models

### Night IR transfer

[RISEF release](https://huggingface.co/RISEF/yolov11s-driver-phone/tree/d1234abd00f5a826012b94d68db3f8f4038419de/weights) verified by SHA-256. The publisher reports 99.91% validation top-1 on its source task. That is an image metric. We used the published resize and normalization with the existing square-root corrected [3MDAD Night IR2](https://sites.google.com/site/benkhalifaanouar1/6-datasets) dashboard image repeated across channels. This view differs from the mirror. The ONNX graph already outputs probabilities.

Measured 19 drivers, 304 clips, 5,544 sampled frames. All 1,346 frames in 76 call or messaging clips were below 0.50 phone score before applying face validity. At the project's experimental 0.25 high, 0.15 low and 0.39 s dwell, face-masked fresh starts were 0/38 call and 0/38 messaging clips. Only 827 of those frames had valid face input. The model missed even before face filtering at its own decision boundary. Zero false starts in 190 other-action clips over an estimated 0.1924 sampled hours, no hit latency defined. GPS and taking a picture were excluded because of possible phone use. One start in those excluded clips. Clip resets and estimated 5 Hz timing prevent interpreting this as an uninterrupted driving rate. Do not tune thresholds to rescue this model on this data.

### Generic phone localization

Measured on deterministic positive-box samples from [DMS Project](https://universe.roboflow.com/himanshis-workspace-eaqo0/dms_project-uoj4y/dataset/2) and [ADMS Final](https://universe.roboflow.com/lable-hhkbv/adms_final_3-gzvfv/dataset/1), labeled CC BY 4.0 in local manifests. Grayscale conversion, repeated channels, aspect-preserving padding. Design thresholds were phone confidence at least 0.25 and box intersection-over-union at least 0.50 with the sampled annotation. Each column contains 160 positive examples. The two sources may label different extents. No negatives, phone-grip truth or temporal metrics in this test.

| Download | DMS matched | ADMS matched | Published Pi 5 median | Estimated share of a 200 ms sample period |
|---|---:|---:|---:|---:|
| [320 FP32](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | 45 | 25 | 37.356 ms | 18.7% |
| [320 INT8](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | 44 | 27 | 36.831 ms | 18.4% |
| [480 INT8](https://huggingface.co/Arm/yolo26n-480-int8-onnx-raspberrypi5) | 51 | 28 | 88.090 ms | 44.0% |
| [640 INT8](https://huggingface.co/Arm/yolo26n-640-int8-onnx-raspberrypi5) | 57 | 26 | 166.050 ms | 83.0% |

Arm reports four CPU threads. Estimates divide the cited median by 1,000 ms / 5 samples per second. This is wall-time occupancy, not CPU utilization. At the largest size, only an estimated 34 ms per sampling period remains if serialized. Face frames are due every 66.7 ms. Even the smallest candidate needs concurrent profiling. Arm's reported speed advantage from INT8 at the smallest size is slight. In an additional measured test, supplying the true box center for a half-width square crop at 320 INT8 gave 45 and 18 matches. Simply zooming in failed to give consistent improvement.

## What changed in our own replay

Measured continuous SynDD mirror development on 10 drivers, 20 videos, 80 call or message events, 0.78389 labeled other-action hours. Only new starts count. Action labels cannot confirm actual possession. Repeated development use excludes independent claims.

| Rule | Fresh events | Other-action starts | Starts/h | Median / p95 hit latency |
|---|---:|---:|---:|---:|
| Phone detector | 39/80 | 30 | 38.27 | 0.8 / 8.8 s |
| Optional skeleton | 40/80 | 32 | 40.82 | 0.8 / 6.6 s |
| Held-object classifier added to detector | 46/80 | 67 | 85.47 | 0.9 / 4.0 s |
| Classifier and optional skeleton | 43/80 | 63 | 80.37 | 0.8 / 4.0 s |

Reject the context multiplier. It amplified some incorrect phone candidates. The measured 36/45 held-phone still-image success used ground-truth boxes. That bypassed detection errors. For the separate legacy texting-only experiment, image, arm and combined scores produced 25, 23 and 24 fresh hits respectively out of 40. Their other-action start rates were 87.48, 108.26 and 60.15 per labeled hour. Calls were negatives there. Keep that experiment separate.

## Recommended build order

1. Use the [V-COCO roles](https://github.com/s-gupta/v-coco) and [HICO-DET labels](https://github.com/fredzzhang/hicodet) for supervised transfer. Locally measured 538 hold-phone pairs but only one explicit no-interaction phone pair in HICO training. The 632 COCO candidate boxes with no person annotation are unverified. Review actual supports before promoting any negative. Include phones resting on laps, mounted phones touched briefly, cups, remotes and empty hands near the ear. Avoid image-source shortcuts by balancing settings and camera views.
2. Prioritize [Drive&Act inner-mirror NIR](https://driveandact.com/) for camera transfer. Local training metadata audit found 84 phone interactions, 53 placement/movement, 50 retraction and 49 reach annotations. Use them to find release and pickup boundaries. Verify held, resting and unknown intervals independently. [DMD's release notice](https://github.com/Vicomtech/DMD-Driver-Monitoring-Dataset) says the current distribution has removed IR and depth. Do not budget for those streams.
3. Train on detector proposals as well as correct boxes. First classify phone vs lookalike, then classify support by a hand vs resting or unknown. Include jitter and missed proposals. Keep the existing shoulder, elbow and wrist track as optional context, with visibility flags and phone-relative motion over time. Never suppress a stationary held phone merely because it is still. No mandatory fingers, no duplicate pose model. An unobserved wrist is missing evidence. Do not replace it with a negative label.
4. Compare the same frozen proposals with and without interaction features. Split by driver before training. Select the operating point using fresh recall at a fixed false-start budget and report misses, observation coverage, negative hours, median and tail delays. A new independent set with explicit holding labels is required to verify 80%. The consumed SynDD test stays closed.
5. Export only accepted students. Profile on the actual Pi with face, existing pose, other models and fusion active. Preserve at least 15 face fps. Only measure throughput, CPU, memory and temperature. No frame or video storage. Invalid input remains false/null. Fusion owns alerts.

## Reproducibility

Laptop research folder D:/rtdms-data/texting-ir-clean/syndd-wide/transfer-probe has the checks, hash-pinned ONNX artifacts and numeric results. Use the RTDMS-texting models/distraction working directory and .venv-eval with PYTHONPATH set to src;scripts;../../fusion/src. Run check_night.py, check_arm.py, check_arm480.py, check_arm640.py and check_oracle.py there by absolute path. Use the existing approved public data. The other reports are direct-v1/replay.json and pose-probe/paired.json. See [[Texting Body Pose]]. No model was installed into the live pipeline.

