# RTDMS | Texting detector comparison

**Decision — retain the new classifier for research. Keep live texting disabled.** Reducing false alarms helped, but seven of fifteen phone interactions were missed. The largest remaining problems are early visual evidence, differences between drivers and ambiguous labels.

## Laptop measurements

All measurements below come from local development replay. The original [Drive&Act](https://driveandact.com/) mirror validation partition contains two drivers, four videos, fifteen broadly labeled phone interactions and 0.963 hours of labeled negative exposure. No test driver was scored. Both versions assume the face is valid and use the real fusion decision with no actuators. These are not Pi results or estimates of literal texting in a real fleet.

| Metric | Original spatial pilot | New ONNX context classifier |
|---|---:|---:|
| Interactions detected | 7/15 | 8/15 |
| Recall | 46.7% | 53.3% |
| Detected within one second | 4/15 | 4/15 |
| False alerts | 7 | 1 |
| False alerts per labeled negative hour | 7.27 | 1.04 |
| Median latency among hits | 0.75 s | 0.89 s |
| 95th percentile latency among hits | 4.94 s | 11.87 s |

The remaining false alert occurred during laptop use. The drivers scored 5/7 and 3/8. The small validation set and repeated development comparisons limit generalization. The higher recall did not improve the number of timely detections.

## What changed

The frozen phone and contact network now supplies a regularized linear classifier with local evidence and wider work-area context. The classifier trained on 55,720 labeled samples, including 3,007 interaction samples. No earlier team models, recordings or crop caches were used. The classifier and locator share one inference graph. The new ONNX file measures 831,704 bytes. Thirty real validation crops gave a maximum output difference of 0.00000066 against PyTorch and no cutoff changes in that check.

Training-driver folds chose an initial cutoff near 0.889. That detected 5/15 and gave one false alarm on cached features. Development sweeps compared lower thresholds, a short median filter, confidence mixing, shorter dwell and a nonlinear readout. We selected an exploratory cutoff of 0.825 with minimum localized evidence 0.25 and 0.5 seconds of continuous evidence. The table reports a separate end-to-end pass on the same development videos using ONNX. This is implementation verification, not independent confirmation of accuracy.

## Recommended work in order

1. **Fix early evidence.** Independently review hand position, phone visibility and the true start of manual use on training subjects. Annotate before, during and after interaction, including high phones and wheel occlusion. Keep invisible positives in the evaluation denominator. Measure when the phone first becomes visible.
2. **Train on confusing actions.** Add training-driver laptop, paper, wallet, control-panel, idle-hold and call examples. Give the spatial head explicit targets for contact and active use. Keep ambiguous labels masked. Never train on the development failures themselves.
3. **Use motion only where it helps.** Compare a causal sequence of hand-to-device movement and existing calibrated gaze against the static model. Include road glances during texting. Reject any variant that only improves late detections.
4. **Verify independently.** Lock selection before opening the test split. Report composing versus broad handheld use separately. Target-camera accuracy stays unknown until separately authorized validation. Pi checks remain cost-only.

## Local handoff

Worktree C:/Users/youss/projects/RTDMS-texting on phone/texting-ir. The [runbook](file:///C:/Users/youss/projects/RTDMS-texting/models/distraction/docs/TEXTING_CLEAN.md) has exact commands. The model and reports are under D:/rtdms-data/texting-ir-clean/driveact/context. Use onnx-replay.json for the primary result. The ONNX SHA256 is 37fb6cde99dede9e2b0657b04640593226226ce6944d14a6ad57ec1181a47d50.

All 28 focused tests and Ruff checks passed. The broader distraction suite had 186 passes and four pre-existing failures in the old demo crop fixtures. No deployment, commits, live changes or Pi measurements.
