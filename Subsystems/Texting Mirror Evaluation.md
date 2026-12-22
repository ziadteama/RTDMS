# Mirror texting evaluation

**Rejected for live use. The requested 80% held-out recall was missed.**

All performance figures and counts are local measurements on the named public datasets. Model IDs, labels, paths and settings are identifiers or experiment choices. The 80% goal and 15 fps floor are project requirements.

| SynDD mirror evaluation | Validation | Held-out |
|---|---:|---:|
| Drivers / videos | 10 / 20 | 10 / 20 |
| Any active fusion alert during texting | 32/40 | 27/40 (67.5%) |
| New fusion alert during texting | 23/40 | 20/40 (50%) |
| False alerts, including carry-ins | 43 | 74 |
| Labeled negative hours | 0.9144 | 0.7425 |
| False alarms per labeled negative hour | 47.02 | 99.66 |

The stricter definition matches clips that raised a new alert. An alert already active at the clip boundary counts for coverage and can yield zero delay. For held-out fresh starts, 16/40 clips alerted within a second. Median delay among hits was 0.5 s and p95 was 1.4 s. Coverage-based median was 0.2 s and p95 was 1.4 s. These are replay timestamps, excluding hardware compute and actuator delay. Carry-ins count against negative clips too. The rate is conditional on labeled actions and cannot predict ordinary driving exposure.

Held-out coverage was 16/20 for right-hand texting and 11/20 for left-hand texting. One driver had zero hits. Usable labeled ticks were 87.36%. Eating accounted for 14 false alerts, ordinary driving for 11 and singing or dancing for 11. The model confuses distracting actions with using a phone. There is no proof the network actually localizes the phone.

## What ran

Rebuilt wide grayscale crops in memory from original [AI City SynDD](https://www.aicitychallenge.org/ai-city-challenge-dataset-access/) A1 rear-view IR. The release's class definition identifies 5 and 6 as text right and left. Its README says A2 has no annotations. No A2 guesses or Drive&Act interaction labels counted as texting. Data stays local under the [release terms](https://www.aicitychallenge.org/wp-content/uploads/2024/01/DATASET_LICENSE_AGREEMENT_2024_Track3.pdf).

Driver-disjoint within this experiment. 47 train drivers, 10 development, 10 test, 2 quarantined. No claim of project-wide historical blindness. 32,016 training samples and 6,802 validation samples. Original mirror crop 1408 × 1056 at (512,0), grayscale resized to 256 × 192 and timestamp area masked. Training trims 0.5 s edges, excludes long or ambiguous labels and separates calls, eating/drinking, controls and reaching. This is supervised confuser training, not an explicit phone detector. Compared [MobileNetV3 Small](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.mobilenet_v3_small.html) and [Large](https://docs.pytorch.org/vision/stable/models/generated/torchvision.models.mobilenet_v3_large.html) from ImageNet. Summed RGB stem for grayscale. Large used weighted cross entropy, texting boost 1.5 and smoothing 0.002. Selected epoch 5 of 9 by validation frame recall at the negative 99th percentile. ONNX probability error below 0.000005 on external samples.

The small model required 103.89 false alarms/h for 80% validation coverage. A two-model blend added cost. Rolling votes gave at least 58/h at that coverage. Selected the least noisy single-model setting reaching the coverage target on validation, with no claim of adequate fresh starts. Frozen large ONNX, high 0.25, low 0.15, dwell 0.39 s, EMA alpha 1. Lock and result are included. No tuning on test. Continuous 5 Hz sampling through unlabeled gaps, scoring only unambiguous labeled ticks, retaining every positive in the denominator. Repository LiteRT face landmarks provide availability. Windows blocked MediaPipe. Invalid input returns false/null. Fusion owns decisions. No recording, live alerts, deployment or commits.

Additional [3MDAD Night](https://sites.google.com/view/ihsen-alouani/datasets) [public source](https://www.kaggle.com/datasets/anouarbenkhalifa/3mdad-multimodal-driver-action-distraction) supplied 608 checksum-verified front IR images from 304 clips and 19 drivers. At a fixed 0.5 threshold, the large model found 7/76 positives with 5/532 false positives. The small model found 2/76 with 14/532 false positives. Sparse frames measure transfer only. All those subjects have already contributed to that diagnostic.

## Verification and handoff

Cursor workers implemented the runtime, larger training run, temporal search, scoring fixes, lock routing and synthetic tests. Astra ran the experiments and checked the results. 65 texting tests passed and scoped Ruff passed. The full distraction suite still has 4 pre-existing failures in test_demo_fixes.py around a missing crop. The source is uncommitted in RTDMS-texting on phone/texting-ir. Use the archive as a source overlay for that checkout. It excludes media, weights, environments and unrelated project files.

Single-thread laptop ONNX on a synthetic grayscale input measured 4.54 ms median and 5.89 ms p95 over 100 timed calls after 10 warmups. There is no loaded Pi result. Keep inference experimental. Only cost, memory, CPU and temperature checks on the loaded Pi are permitted. The face floor and target-camera accuracy remain unverified.

From models/distraction with PYTHONPATH set to src;scripts;../../fusion/src;../face/src, inspect D:/rtdms-data/texting-ir-clean/syndd-wide/lock.json and large/test-final.json. Do not rerun the exclusive score or overwrite that lock. Verify with PowerShell.

~~~powershell
& ../../.venv/Scripts/python.exe -m pytest (Get-ChildItem tests/test_texting*.py).FullName -q
& ../../.venv-eval/Scripts/python.exe -c "from texting_select import read_lock; print(read_lock('large'))"
~~~

**Next Cursor task** — use Graphify first. Work only in new training-side files. On training drivers only, create out-of-fold errors by leaving entire drivers out. Mine persistent false detections in eating, ordinary driving and other action classes. Label phone visibility on permitted training images and train an auxiliary phone-localization head, keeping one exported grayscale backbone. Evaluate on development drivers with both definitions, cost and false alarms. Reject shortcuts based on action order, timestamp or driver. Never call the consumed test independent again for a revised model. A new independent claim requires fresh explicitly labeled drivers. Keep original Drive&Act work separate. No new recordings or deployment.

At each checkpoint save the diff including untracked files, commands, metrics and a Done / Next / Open note. If Cursor stops, Astra reads that note and the diff, reruns checks and finishes that same task from the checkpoint. No restart or skipped steps. Return the next task to Cursor when available.

## Frozen replay diagnostic

Measured from unchanged held-out scores and fusion decisions. No selection or threshold changes. Among 275 labeled negative intervals, 53 had alerts. Of 74 counted false alarms, 39 were new starts inside negatives (52.5 per labeled negative hour), 35 already active on entry (33 started outside unambiguous labels, 2 inside negatives). The conservative total remains 99.7 per labeled negative hour. There were 21 counts beyond the first per affected interval. Of counted negative segments, 45 lasted at most a second inside the label and 18 lasted at least two seconds. Two drivers accounted for 42 counts. Of 13 uncovered positives, 2 had no unambiguous ticks and 3 had ticks but no valid input. Keep all in denominator.

Next compare shared-backbone phone-in-hand evidence versus the existing action classifier on training and development drivers. Diagnose driver concentration, label boundaries and visibility first. Track false starts, carry-ins, time active and repeat starts separately. Avoid test-driven cutoff selection. No deployment.
