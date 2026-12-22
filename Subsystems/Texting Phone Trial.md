# Phone-aware texting trial

**Decision** Keep live alerts off. A phone localization head removed four false alerts at unchanged development recall. It has not demonstrated the requested 80% new-alert recall on independent drivers.

All counts, times and rates below are measured locally or calculated from local measurements. Thresholds, settings and sampling choices describe the experiment. Model and dataset names are identifiers. The 80% target comes from the user.

## Matched replay

Same 10 SynDD development drivers, 20 continuous mirror IR videos, 40 labeled texting intervals and 0.91444 hours of unambiguous labeled negative exposure. Each row used the same face mask and existing fusion decisions. The previous independent test remains closed. Results below cannot be compared directly with its 99.7 false counts per hour.

| Development setting | Active during clip | Fresh start | False counts | False/h | Median fresh delay | p95 fresh delay |
|---|---:|---:|---:|---:|---:|---:|
| Action only | 32/40 | 23/40 | 43 | 47.0 | 1.0 s | 12.0 s |
| External phone detector, scale 0.05 | 25/40 | 20/40 | 11 | 12.0 | 0.9 s | 12.0 s |
| Shared phone head, scale 0.15 | 32/40 | 23/40 | 39 | 42.6 | 1.0 s | 12.0 s |

All three use high 0.25, low 0.15 and 0.39 seconds of sustained evidence. Scores combine action confidence with min(1, phone evidence / scale). The scale was explored on validation. Delays condition on hits. Active coverage includes carry-ins, while fresh recall requires a new fusion start. Count an already active alert on entry to a negative interval. Rates describe labeled actions, not naturalistic road time. Availability was 84.53%. The joint setting produced a fresh start within one second on 12/40 clips. Its four removed counts came from normal driving and talking to the right passenger. All seven call-related false counts remained.

A longer dwell and different thresholds gave 24/40 fresh, 26/40 covered and 15 false counts (16.4/h), median fresh delay 1.5 s and p95 13.6 s. At those same thresholds without a phone head, there were 21 fresh, 28 covered and 28 false counts. Settings were 0.15 high, 1.19 s dwell and 0.5 scale. At 0.45 high and 0.39 s dwell the action-only control already reached 23 fresh and 19 false counts. The localization head is not a clear winner. Decaying the external detector score briefly through low confidence reached at most 30/40 coverage. Invalid input always resets state.

## Data, fit and checks

Cursor implemented the teacher replay, train sampling, shared head, fitting and comparison code with synthetic tests. Astra aligned the subsampled teacher clock to the action frames, checked results, integrated export and runtime, and ran the experiments. No new recordings, deployment, commits or test-set tuning. Original work remains intact.

* Local [YOLO11s source](https://github.com/ultralytics/assets/releases/tag/v8.3.0) served as a laptop-only teacher. It saw a phone at confidence 0.15 or above at least once in 38/40 calls and 29/40 texting clips. Neither presence nor absence reliably identifies texting. Review [Ultralytics licensing](https://www.ultralytics.com/license) before any redistribution. No model weights or media in the source archive.
* Original [SynDD](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/) training data, 94 videos from 47 drivers. Out of 16,008 training samples, retained 2,431 phone pseudo-boxes (853 texting, 1,578 calls) and 6,467 negatives, skipping 7,110 ambiguous or unsupported examples. Calls received half weight. Only 22 negatives qualified for double weighting because the frozen classifier had already seen these drivers. This is in-sample mining, not out-of-fold. Teacher boxes can be wrong.
* Frozen grayscale MobileNetV3 Large features at strides 8 and 16 feed a 24 × 32 phone-center heatmap trained for 6 epochs. Original validation action scores were unchanged. Single ONNX export 16,860,481 bytes. Maximum absolute output errors against training on synthetic inputs were 0.00000358 for action logits and 0.000197 for the heatmap. Confidence is uncalibrated. There is no explicit hand tracking or phone-to-ear relationship yet.
* External diagnostic only. [DMS Project](https://universe.roboflow.com/himanshis-workspace-eaqo0/dms_project-uoj4y/dataset/2) and [ADMS Final](https://universe.roboflow.com/lable-hhkbv/adms_final_3-gzvfv/dataset/1), CC BY 4.0, grayscale conversion and resize. Sampled 160 phone-labeled training images per source. The heatmap peak fell inside the annotated box in 102 and 71 respectively. This positive-only check cannot estimate detection precision, recall on driving clips or false alerts. No external boxes used for training.
* Paired synthetic laptop CPU timing, one ONNX thread per model and 100 timed calls each after 20 warmups. Median/p95 in ms were 4.55/6.33 baseline and 4.60/6.93 joint. Concurrent replay increased joint median to 10.78 ms in a separate run. No Pi speed, loaded system throughput, thermal or real camera result. CPU-only evaluation imported no torch. Signal output is (texting, p_texting), invalid input gives (False, None). No actuator control.
* Scoped Ruff passed. 102 texting tests passed. Full distraction tests had 260 passes and the same 4 pre-existing test_demo_fixes.py failures. Two warnings concern legacy ONNX export.

## Handoff

Branch phone/texting-ir in the RTDMS-texting worktree. Laptop data root D:/rtdms-data/texting-ir-clean/syndd-wide. Keep phone-head/joint.onnx with phone-head/export.json. Never overwrite lock.json, large/test-final.json or the prior runs. The code archive is an overlay for the existing repo. From models/distraction run these checks in PowerShell.

~~~powershell
$env:PYTHONPATH='src;scripts;../../fusion/src'
& ../../.venv/Scripts/python.exe -m pytest (Get-ChildItem tests/test_texting*.py).FullName -q
& ../../.venv-eval/Scripts/python.exe scripts/texting_phone_audit.py
~~~

Reproduction order in an isolated experiment directory is texting_phone_trainset.py and texting_phone_replay.py with --weights pointing to the local yolo11s.pt, then texting_phone_eval.py, texting_phone_memory.py, texting_phone_fit.py, texting_phone_compare.py and texting_phone_audit.py. Existing wide training checkpoint, development masks, action scores and original licensed public data are required. The fit script resumes from head weights but does not preserve Adam moments. The recorded run was uninterrupted.

**Next Cursor task** Use Graphify first. Generate out-of-fold training-driver errors in a new experiment directory, preserving every old result. Review public train-only examples for actual handset visibility and phone near ear versus lower hand. Include calls and eating as hard action negatives. Evaluate a phone-to-face location feature against a matched action-only control. Check false counts and fresh starts by driver, latency and coverage. Do not tune on the consumed test. Independent proof needs new labeled drivers. No team recordings, live changes or commits.

Save files, commands, done, next and open problems after each stage. If Cursor stops, Astra reads the last checkpoint and diff including untracked files, reruns checks and finishes that same task. No restart or skipped steps. Hand the next task to Cursor when available.
