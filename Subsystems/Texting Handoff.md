# Texting detection | Astra handoff

[[Distraction Subsystem]] · [[Project Log 2026-11]] · [[Orchestration Playbook]] · [[Texting Astra Prompt]] · [[Texting Research]] · [[Texting Build]]

## Research checkpoint | 2026-12-20

**Astra owns review. Cursor owns the next bounded implementation task.** No worker dispatched yet. Live texting stays disabled.

**Done** Read the [brief](../models/distraction/docs/TEXTING_RESEARCH_BRIEF.md). Saved the linked research, build book, prompt and [metadata audit](Texting%20Audit.py). No code or model changes. No new commits. Initial checkout app/crash-alarm at 0fa0d3a has unrelated edits and an untracked brief. These new vault files are uncommitted.

**Evidence** Ran python outputs/audit_labels.py work/labels.zip against the [official activity archive](https://driveandact.com/dataset/iccv_activities_3s.zip). Cited metadata yielded 90 interaction groups, 19 in test. No footage inspected, training, project tests or Pi measurements.

**Open** Resolve legacy phone zone, ROI visibility, label definition, data rights and acceptable nuisance rate.

**Next** Start [[Texting Build#1. Map interfaces]] from the original checkout. Preserve local changes.

```powershell
git -C C:/Users/youss/projects/RTDMS status --short --branch
```

## Work journal

Append checkpoint notes here using [[Texting Astra Prompt]]. Link verified evidence and update the next action after each review.

### Repository audit and raw-data checkpoint
Astra is implementing directly. Cursor agent help resolved to desktop help only. No delegation claimed. Branch phone/texting-ir in C:/Users/youss/projects/RTDMS-texting based on local 0fa0d3a to match the current integration. Original dirty checkout and previously trained artifacts unchanged. No commits.

**Done** Traced stream.py, Hybrid.feed, pi sources and fusion.decide. Default live path suppresses texting. Original distraction baseline failed four demo fixture cases because they supplied None for crops before the upper crop size check. Leave existing work untouched. Created scripts/texting_raw.py in the isolated module. Ruff passed. User requires raw-only fresh SynDD. Drive&Act remains primary, SynDD provides explicit texting. Do not reuse old split files, crops, caches, labels derived by prior experiments or weights.

**Local audit** SynDD A1 has 138 raw videos. Strict rear-view filename, folder and class matching quarantined 71 uncertain rows and one invalid interval. Fresh group split has 47 train, 10 validation, 10 test and 2 excluded drivers. Crop pilot uses a conservative lower strip at 2 Hz, insufficient for release timing. Keep test sealed. Official Drive&Act mirror download and clean environment installation pending. Artifacts outside Git at D:/rtdms-data/texting-ir-clean.

**Next** Check active jobs before resuming. From models/distraction with PYTHONPATH=src;scripts;../../fusion/src run ../../.venv/Scripts/python.exe scripts/texting_raw.py D:/rtdms-data/public/syndd/A1 D:/rtdms-data/texting-ir-clean/syndd --split train --device cuda then repeat with val. Skip completed shards. Verify coverage before using. No acceptance of live accuracy or Pi performance.
### Clean pilot checkpoint
**Done** Raw-only code in the isolated worktree under models/distraction/scripts/texting_*.py, src/rtdms_distraction/texting*.py and tests/test_texting*.py. Added official mirror index, fresh crop pilot, local review, prototype supervised spatial training, temporal state, asynchronous worker, fusion scorer and training/export control. No tracked source was modified. Live path remains disabled. Driver and view eligibility apply to the public datasets only.

**Checks on laptop** All 17 new tests passed. Full distraction suite had 175 passed and 4 baseline fixture failures, unchanged failure names. GPU smoke fit used 2,682 newly sampled crops from 4 train subjects. Synthetic spatial smoke passed. Windows Application Control blocked the new NCNN Python library. Used allowed CPU ONNX Runtime instead. Synthetic maximum logit difference 4.47e-8 for the pilot. No Pi claims. No accuracy inferred. Pilot parity and hashes in private syndd/pilot/parity.json. Verified a training video from official Drive&Act by CRC and decoded frame 26750. Original mirror archive index matched all 29 videos.

**Open** Data jobs in progress. The static SynDD pilot strip is not a visibility guarantee. Drive&Act needs manual spatial review before supervised training. A missing annotation never implies a negative. The worker is isolated and requires caller validity. No production wiring, live evaluation or deployment.

**Next** From the isolated module run ../../.venv/Scripts/python.exe -m pytest (Get-ChildItem tests/test_texting*.py).FullName and inspect job status before continuing. Keep test splits sealed.

### Validation checkpoint | Astra
**Done** See [[Texting Results]] for measured data and [runbook](file:///C:/Users/youss/projects/RTDMS-texting/models/distraction/docs/TEXTING_CLEAN.md). All data jobs ended. The original vault and the isolated phone/texting-ir worktree share RTDMS/.git. No new commits. All implementation files are untracked in the worktree. Original tracked files are unchanged. Earlier pilot counts superseded by this note.

**Evidence** SynDD validation fusion replay hit 3/39 and produced 13 false alarms in 0.88 h under optimistic assumptions. Do not enable. Drive&Act archive SHA256 83789fc21c6c2efe4117cad97dbd6e8c1574817aff5fbe4fdd905a8c299268cc. Full ONNX SHA256 345a9eda02de2c2313f39661da7420a05de5d7a27aa1c4756864dd4936ea1d8d. 19 new tests passed. Four baseline failures remain.

**Next** From RTDMS-texting/models/distraction run ../../.venv/Scripts/python.exe scripts/texting_review.py D:/rtdms-data/texting-ir-clean/driveact --split train for local human review. Missing box/contact labels block supervised fitting. No re-download or retraining of controls needed.

### Spatial pilot checkpoint | Astra
**Done** Branch phone/texting-ir, isolated worktree unchanged base. Added scripts/texting_pilot.py, texting_calibrate.py, texting_mirror_replay.py and tests/test_texting_pilot.py. Private numeric marks in driveact/pilot-roi/draft.json. Separate from human annotations. Interpreted only lower-cabin public research samples. No old model or crop inputs. Measured 54 positive and 70 absent train marks, 14 positive and 16 absent validation marks. Left 30 samples unknown.

**Verified** Refreshed training-only batch-normalization statistics and checked ONNX heatmaps. Provisional centers inside 10/14 validation boxes. Model SHA256 34d13094105fb8efdb2e4ed1b05b17aec3e89a4c4589e303e5d23b7f7149ec17. Fixed NumPy bool incompatibility in the new state machine. Existing files untouched.

**Next** Wait for original and scaled development traces, then rescore both using current code. The in-flight processes loaded the old bool behavior so their summaries must be replaced. Cached per-frame outputs are valid. Run ../../.venv/Scripts/python.exe scripts/texting_mirror_replay.py D:/rtdms-data/texting-ir-clean/driveact --scale 1 then repeat with --scale 2 from isolated module with PYTHONPATH=src;scripts;../../fusion/src. No live alerts. No commits.

### Spatial replay decision | Astra
**Done** See [[Texting Spatial Pilot]] and [[Texting Results]]. Local changes only, no commits. Worktree phone/texting-ir at 0fa0d3a. Completed all replay jobs and rescored both with corrected bools. Native validation hit 7/15 with 7 false alarms. Spatial pilot fails. Full distraction suite 181 passed and 4 baseline failures. Focused 23 passed. Local AST refreshed.

**Next** At models/distraction in that worktree, run ../../.venv/Scripts/python.exe scripts/texting_review.py D:/rtdms-data/texting-ir-clean/driveact --split train for independent local review. Keep the draft marks separate. Human review is possible now using existing public data.

**Open** Contact and visibility labels, train-only confusers and grouped temporal fitting. No Pi deployment or target validation. Full commands and scope in docs/TEXTING_CLEAN.md. No running jobs.

### Context readout | Astra
**Done** [[Texting Context Update]] records candidate selection, direct ONNX validation, risks and checks. Branch phone/texting-ir in RTDMS-texting, HEAD 0fa0d3a. New files uncommitted. The context experiment is under scripts/texting_context*.py, scripts/texting_features.py, src/rtdms_distraction/texting_context.py and tests/test_texting_context.py. Dataset and checkpoints outside Git. No jobs running.

**Evidence** Direct ONNX replay on the original development videos found 8/15 interactions, one false alarm and 4/15 timely hits. Test data still sealed. All 28 focused tests passed. Four baseline failures unchanged.

**Next** Review onset and visibility on training drivers. Start from the isolated distraction module with ../../.venv/Scripts/python.exe scripts/texting_review.py D:/rtdms-data/texting-ir-clean/driveact --split train. Keep human labels separate. No live activation or recording.

## Wide mirror checkpoint
Done — fresh SynDD mirror training completed. Measured epoch 5 selected, ONNX max probability error 0.00000871. Public 3MDAD transfer at 0.5 caught 2/76 positive frames with 14/532 false positives. Cursor owns offline candidate and independent replay tests in RTDMS-texting. Astra owns data, verification and acceptance.
Next — finish validation mask and score jobs under D:/rtdms-data/texting-ir-clean/syndd-wide. Freeze before independent test. No deployment.
Open — cross-camera transfer failed, Pi unverified. If Cursor stops, read latest checkpoint and diff including new files, rerun focused checks, finish the same task without restarting or skipping. Return next task to Cursor.

### Cursor review and validation
Done — measured small ONNX replay at 5 Hz using repository LiteRT landmarks, 20 validation timelines. Selected clips counted as covered when fusion active. Fresh starts also reported separately. Added negative carry-ins and long negatives. Lowest false rate among 198 grid settings covering at least 80% was 103.89/h with 32/40 covered and 21 fresh. Rejected. Cursor supplied inference, independent tests, large fit, smoothing, scoring fixes and lock tooling. Astra reran 60 texting tests, all passed. Windows blocked MediaPipe DLL. Use repository LiteRT backend. YuNet optional proxy unused.
Next — large run started on 32,016 train frames, 6,802 validation frames. Check large/epoch-*.json, training.pt and best.pt. Resume via texting_large.fit(load("train"),load("val")). Export, val predict, then texting_select.py grid --model large. No locked test yet.
Open — Pi cost, sparse negatives, camera transfer, few drivers. Lock once before touching test. Keep alerts off.

### Large candidate checkpoint
Measured on laptop — epoch 5 of 9 selected. Export probability error below 0.000005. External 3MDAD midpoint caught 7/76 frames, 5/532 false. Large model validation 32/40 active clips vs 23 fresh starts at high 0.25 and dwell 0.39 s, 43 false on 0.9144 h. Synthetic single-thread laptop inference median 4.54 ms, p95 5.89 ms. Pi unknown.
Next — Cursor rolling vote comparison, then freeze single candidate with texting_select.py. Never activate on vehicle. Resume from results in syndd-wide/large/grid.json. No change to original project code.

## Frozen result — rejected
Done — [[Texting Mirror Evaluation]] records the completed independent test, 27/40 active and 20/40 fresh, 74 false in 0.7425 labeled negative hours. 65 focused checks passed. No live activation.
Next — training-only out-of-fold mining and explicit phone evidence. Preserve the root lock and large/test-final.json. No repeat tuning on these test drivers.
Open — 80% goal unmet. Goal tracker reported usageLimited. No fresh annotated A2 test available. Pi cost unknown.

### Phone-aware trial
Done — [[Texting Phone Trial]] records the shared heatmap ONNX, teacher comparison and audit. Development only. At unchanged thresholds, 43 false counts fell to 39 with 23/40 fresh starts. 102 texting tests passed. All jobs finished. No deployment.
Next — out-of-fold training errors and explicit phone relative to face, then new independent drivers. Preserve original frozen lock. Open — existing teacher misses low-held phones, calls trigger false alerts, Pi unverified.

### Phone geometry and out-of-fold training
Done — validation replay used identical face masks on 20 development videos. At high 0.25 and dwell 0.39 s, near-face suppression dropped fresh detections from 23/40 to 21/40 and false counts from 39 to 35. All 7 call errors were carry-ins, none started during annotated calls. Reject this suppression rule. Evidence under syndd-wide/relative-v1/metrics.json.
Next — finish driver-grouped error mining and paired base/mined models in oof-v1 and mined-v1. Review both controls at fixed settings. Keep locked test closed. No recording or activation.
Open — clip boundary ambiguity and missed positives. Read diff and latest checkpoint before resuming.

### Completed matched replay
Done — [[Texting Driver Mining]] contains the paired run, boundary audit, graph update and verification. Fresh Small control 25/40 with 99 false counts versus weighted Small 24/40 with 136. Reject both changes. All 142 texting tests passed. No live changes or running jobs.
Next — public train-only transition and visibility audit, isolate negative-only weighting. Open — independent target remains unmet, test consumed earlier, Pi unknown. Follow the existing handoff rule.

### Overnight checkpoint 2026-12-21 07:40 local
Done — [[Texting Driver Mining]] now includes the rejected negative-only variant (measured 22/40 fresh vs control 25/40, 140 vs 99 false), transition and proxy visibility audit, new Night protocol and verification. Four Cursor tasks checked by Astra. No commits or live changes.
In progress — public 3MDAD IR2 download via scripts/texting_night.py. Check PIDs 31828 and 31240, syndd-wide/negative-v1/night-resume.log and extra/night-six.json BEFORE resuming. First attempt got 404 after many redirects. Resumed with one public archive redirect in RAM and 3 threads. If interrupted use .venv, import texting_night as n, e=n.texting_extra, request e.URL with Range bytes=0-127 stream=True, validate 206, Content-Range and HTTPS storage.googleapis.com host, assign e.URL=r.url in process only, n.WORKERS=3, n.run(). Never log the signed location. CRC-checked existing files are skipped. Verify complete manifest against catalog. Preserve sources.json.
Next — Cursor to implement offline sequential face coverage and attainable dwell audit per Night protocol using .venv-eval and ../face/src on PYTHONPATH. Avoid importing texting_night in eval (requests absent). Astra checks results before training. Unresolved — timebase, independent mirror data, Pi throughput, 80% fresh target. If Cursor stops read note + diff including untracked files, rerun checks, finish same checkpoint and hand next task back.

### Night training checkpoint 08:50 local
Done — verified complete download and all CRCs. Cursor coverage script and independent replay matched every flag in OUT/night-dev/replay.json and coverage.json. Measured perfect-score ceilings 29/38 raw and 32/38 corrected. See [[Texting Driver Mining]] for frozen protocol.
Running — scripts/texting_night_fit.py .venv full grouped run, log OUT/night-dev/train.log. Check running Python and fold JSONs before any resume. Use --fold only for unfinished folds. Cursor also writing scripts/texting_night_eval.py with tests. Astra to verify metadata keys, CPU ONNX and fusion metrics in .venv-eval with PYTHONPATH src;scripts;../../fusion/src;../face/src. Do not repeat completed work. No SynDD test, commits, recordings or live changes.

### Night grouped replay complete 08:59 local
Done — all Cursor workers reviewed. No running jobs. See [[Texting Driver Mining]] for measured 10/38 fresh starts, 0/266 negative clips on very short estimated exposure, onset timing and limitations. All 198 texting tests passed. No promotion. Preserve OUT/night-dev/fit-v1 and coverage.json.
Next — use Cursor for bounded binary auxiliary loss trial on same Night folds in separate output, matched fixed operating point. Keep any calibration inside training folds. Verify exact source-frame exposure and guard against treating cold-start short clips as continuous drives. Open — independent mirror goal unmet, frame rate and Pi throughput unknown. If interrupted read this checkpoint and diff including untracked files, rerun checks and finish the same task. No recordings, live changes, commits or consumed test.

### Auxiliary fit underway 09:38 local
Done — cursor trainer reviewed. Trial protocol in [[Texting Driver Mining]]. Running .venv scripts/texting_night_aux.py followed by .venv-eval import texting_night_eval as e, set e.FIT='aux-v1' and run e.run(). Log OUT/night-dev/aux.log. Check processes and completed fold metadata before resuming with --fold for missing folds only. Cursor preparing texting_night_compare.py. Next verify matched paired metrics, lint, tests and graph. Independent goal remains open.

### Transfer checkpoint 09:47 local
Done — paired auxiliary result and verification in [[Texting Driver Mining]]. New one-variable transfer trial running. Check OUT/night-dev/transfer.log and transfer-v1 fold metadata first. Reproduction in .venv using texting_night_fit as n, override n.build with function returning texting_wide_fit.build(False) after strict loading net from OUT/mined-v1/base/final.pt (SHA256 44897f653e79559025b5ce8c6d900c2ae6ae6c0fabaeabf11ddba7e4d7a5aeef, epoch 5). Set n.DEST to OUT/night-dev/transfer-v1, call n.run() or only missing fold IDs. Automatic .venv-eval replay with texting_night_eval.FIT set to transfer-v1. Next run texting_night_compare with AUX set to transfer-v1, preserve fit-v1. No test access.

### Transfer completed 09:54 local
Done — no active jobs. Measured 22/38 fresh on grouped Night development, 9 false starts on 266 negatives. See [[Texting Driver Mining]]. No promotion. Preserve OUT/night-dev/transfer-v1 and paired.json.
Next — Cursor to combine the SynDD initialization and auxiliary objective as the remaining matched trial in a separate directory. Keep original operating point. Compare discrimination and false starts as well as recall. Validate any calibration only inside training folds. Independent mirror data, source timing and Pi throughput still open. Resume from this note and diff, rerun checks if interrupted. No consumed test or live changes.

### Combined checkpoint 10:40 local
Running — combined trial via texting_night_fit.build override as in transfer checkpoint then texting_night_aux.DEST=OUT/night-dev/transfer-aux-v1 and texting_night_aux.run(). Log transfer-aux.log. Also denser public data retrieval PIDs 21120 and 28392, log OUT/night-dev/night-two.log. Check running jobs, files and manifest before resuming. See [[Texting Driver Mining]] for protocol. Never overwrite night-six.json. Preserve ongoing jobs.

### Combined trial complete and full-rate replay queued 10:46 local
Done — 18/38 fresh vs 22/38 transfer only. No promotion. See [[Texting Driver Mining]] for full exposure and timing. Cursor dense script verified with synthetic tests.
Running — 3MDAD retrieval PIDs 21120/28392 session 22049. Waiting PowerShell PID 35108 session 61378 checks extra/night-two.json and CRCs, then runs .venv-eval scripts/texting_night_dense.py once for masks then --model fit-v1, aux-v1, transfer-v1, transfer-aux-v1. Check OUT/night-dev/night-two.log and dense-replay.log before resuming. Do not duplicate running jobs. If interrupted use saved functions helper dense for incomplete data only, chain for replay if no existing masks, or run only missing stages manually. PYTHONPATH=src;scripts;../../fusion/src;../face/src.
Next — audit all 304 masks against durations, recompute starts from dense.json with invalid resets on every tick, time offsets 2*j source frames, perfect-score ceiling, fresh gains/losses vs sparse, false per estimated labeled hour and latency. No test reopening. Independent mirror data and Pi throughput unresolved.

### Dense replay and acquisition audit completed 11:52 local
Done — all jobs finished. Verified 16,328 selected public IR frames and four ONNX replays. See [[Texting Driver Mining]] and OUT/night-dev/dense-audit.json, dense-center-audit.json and dense-clahe-audit.json. Measured original full-rate ceiling 27/38 and transfer actual 18/38 with 10 false starts. Centered search increases ceiling to 31/38 but actual 21/38 with 13 false. No change adopted. No live edits or commits.
Next — Cursor bounded work on temporal evidence from short training clips. Preserve held-out drivers, never learn from pooled evaluation scores, keep separate outputs. Reuse the existing grouped training schedule, diagnose sustained evidence instead of lowering thresholds. Do not repeat the completed downloads, dense masks or transfer training. Independent mirror goal, actual sampling clock and Pi throughput remain open. On interruption review latest note and diff, rerun checks and finish same job.

### Temporal training checkpoint 12:25 local
Goal remains 80% independent fresh recall, offline only. Branch phone/texting-ir HEAD 0fa0d3a. Uncommitted scripts/texting_night_runloss.py and tests/test_texting_night_runloss.py. Prior Night checks measured 51 passes. See [[Texting Driver Mining]] for the protocol.
Running — PowerShell PID 11436 session 7344, runloss-v1 then runcontrol-v1 using the same trainer with AUX_WEIGHT=0.0 and separate DEST for control. Logs in OUT/night-dev named after each arm. .venv training, .venv-eval texting_night_eval with FIT overridden, texting_night_compare with FIT transfer-v1 and AUX set to arm, then texting_night_dense.run_model(arm). Check process, logs and fold JSONs before any resume. Never overwrite other arms or reopen SynDD test. No user recordings or deployment.
Next — check completion and independently audit dense.json per arm via original masks and fusion. Resume missing folds only.

### Temporal comparison finished, pair trial running 13:05 local
Branch phone/texting-ir HEAD 0fa0d3a. Uncommitted scripts/texting_night_runloss.py and tests/test_texting_night_runloss.py. Measured 224 texting tests passing. See [[Texting Driver Mining]] for results. Short diagnostic 33/38 with 35 false starts, not independent. No deployment.
Running — session 28292 PID 27388 log OUT/night-dev/pairloss-v1.log. Check progress and fold files before resuming. In .venv import texting_night_runloss as t, set t.DEST to OUT/night-dev/pairloss-v1 and replace t.peaks with torch.stack([p.unfold(0,2,1).amin(1).amax() for p in scores.split(lengths)]). t.run() then automatic .venv-eval sparse and dense replay. Resume only missing folds on interruption.
Next — audit pairloss-v1/dense.json against runloss-v1 and control at both timings, verify all split hashes, report fresh hits and original exposure. Saved functions helpers runAudit and quick can be adapted with distinct output paths. No recordings, test reuse, commits or live changes. Still need independent verification.

### Temporal trials complete 13:25 local
Branch phone/texting-ir HEAD 0fa0d3a. Uncommitted scripts/texting_night_runloss.py and tests/test_texting_night_runloss.py. No running jobs. Measured 224 texting tests passed, 8 warnings. Scoped Ruff and graph updated. See [[Texting Driver Mining]]. Best short diagnostic 33/38 fresh but 35 false starts across 266 trimmed negatives, estimated 131.58/h. Original timing 24/38 with 11 false starts. Pair training rejected. Full verification still needs independent drivers and mirror data.
Next — Cursor if available, diagnose confusion on runloss-v1 held-out ONNX outputs by checking dominant competing actions for true and false starts, no threshold tuning. Preserve all existing results including dense and sparse masks. Train any learned changes only within training folds. On interruption read this note and untracked diff, rerun tests, finish the same task. No recordings, deployment, commits or consumed test.

### Frozen action audit complete
Measured at onset on runloss-v1 CPU ONNX, verified all scores. No competing single action exceeded summed texting probability on any of the 11 original false starts or 24 true first starts. At shorter timing this happened on only 2/35 false starts and 1/33 true first starts. No call or photograph action outranked texting there. Reject a simple competing-class veto. OUT/night-dev/runloss-v1/competitors.json.
Next — separate spatial evidence trial on training drivers, using a local hand/phone cue to disambiguate confusions. Do not rerun completed training or tune on held-out outputs. Prior checkpoint constraints remain.

### Spatial audit done 13:29 local
No active jobs. Branch phone/texting-ir, no code changes this check. Measured on Night fold 0 training only — a below-chin phone peak passed on 19/30 texting and 16/30 calls. Reject this gate. See [[Texting Driver Mining]] and OUT/night-dev/spatial-train0.json plus occlusion-train0.json. No new alert claims.
Next — use Cursor for a bounded training-only upper-region blur augmentation trial on top of texting_night_runloss with unchanged evaluation and face input. Use a separate arm and restore globals. Preserve prior artifacts. No changes to invalid handling, no reused test, no recordings, no commits or deployment. Goal still open.

### Blur experiment in progress 14:26 local
Cursor created uncommitted scripts/texting_night_blur.py and tests/test_texting_night_blur.py. Measured 231 texting tests passed with 8 warnings, Night Ruff and format clean, Graphify updated. Synthetic CUDA lower region exactly unchanged. Experiment design settings — blur only upper half on 25% of augmented training batches (Gaussian kernel 41, sigma 10, independent random seed 411 per fold). No inference changes.
Running — PowerShell PID 34696 session 99353. OUT/night-dev/blur-v1.log. .venv scripts/texting_night_blur.py followed by automatic sparse evaluation, compare vs runloss-v1 and dense replay in .venv-eval. Check jobs and metadata before resuming missing folds via --fold. Next verify full-rate and diagnostic timing with helpers runAuditPairB and quickPairB. No recordings, live changes, external sharing, commits or consumed test access.

### Blur rejected 14:47 local
Done — no active jobs. Measured 23/38 fresh and 21 false starts vs original 24/38 and 11. See [[Texting Driver Mining]]. Uncommitted scripts/texting_night_blur.py and tests/test_texting_night_blur.py verified. No live changes.
Next — return to the mirror view. Cursor to prepare a training-only SynDD temporal sampler from texting_wide_masks.stream at 5 Hz. Follow texting_wide_data.decode trimming and cleaning, group by video and event ID, never bridge gaps. Sample fixed bounded contiguous windows in RAM, check driver isolation. Then compare matched grouped CE and triple-loss models on continuous validation only using existing fusion and strict fresh starts. No test access, new recordings, commits or deployment. Independent goal unresolved.

### Body pose trial running
Done — see [[Texting Body Pose]]. Measured 1,028/1,596 post-acquisition face-invalid Night samples with a complete arm. Uncommitted texting_arm_features, texting_mirror_clips, texting_pose_collect and texting_pose_trial scripts plus tests. Ruff, Graphify and 244 texting tests passed. No live edits.
Running — D:/rtdms-data/texting-ir-clean/syndd-wide/pose-probe. Original session 21816 resumes sequentially and skips completed caches. Parallel shards train indices 28 onward and val. Watcher PID 16044 automatically trains after 94 train files then evaluates after 20 val files. Check processes, *.err, trial.log and paired.json before rerunning anything. Watcher timeout setting 2 hours.
Next — verify actual export, replay and compare fresh recall, false starts/h and delay. Check face-invalid coverage separately. Independent goal unresolved. If Cursor stops, Astra reads note and diff, reruns checks, finishes from checkpoint and gives Cursor next task when available. No consumed test, captures, sharing, commits or deployment.

### User clarified objective — driver phone in hand only
Supersedes texting action selection. Detect a visible phone held in either driver hand, including calls and passive holding. Exclude mounted, resting and passenger phones. Unclear ownership or invalid input stays unknown. Preserve live API and fusion. No new recordings. The running pose trial is diagnostic only. Save results, avoid further action-only tuning. Next audit existing phone annotations and model assets, then compare direct phone detection with hand association against a wrist-centered crop verifier retaining whole driver view when wrists fail. Explicitly label grip and hard negatives from permitted public data locally. Action labels alone cannot verify possession. Carry forward requested 80% fresh recall target for independent held-phone events, with false starts per labeled negative hour, latency and counts. Prior scores do not measure this. No consumed test or deployment.

### Single-driver scope supersedes passenger handling
User tests one person only. Keep either hand and calls. No passenger logic. Direct object evidence required. Live behavior unchanged. See [[Texting Body Pose]].
Done — uncommitted scripts/texting_grip.py, texting_grip_eval.py, small shared helper edits and tests/test_texting_grip.py. Measured 248 tests passed, 8 warnings. Ruff and Graphify updated. Preliminary cached phone-only face-mask control on SynDD development measured 39/80 fresh action intervals, 30 starts in 0.784 other-action hours, median hit delay 0.8 s. No possession claim.
Running — D:/rtdms-data/texting-ir-clean/syndd-wide/grip-v1. Shards start 0,1,2 step 3. Watcher PID 7152 writes action-proxy.json. After app restart only missing pose train indices 20–27 resumed via PID 29736. Check jobs, logs, errors, diff and untracked files before resuming. No duplicate work.
Next — verify complete reports. Prioritize explicit single-driver grip data over more action tuning. No consumed test, recordings, sharing, deployment or commits.

### Grip-v1 verified, mandatory wrist rejected
Measured 29/80 vs 39/80 fresh proxy events, 15.31 vs 38.27 other-action starts/h over 0.78389 h, median latency 1.4 vs 0.8 s. See [[Texting Body Pose]] for failures, sources and metadata audit. No explicit held-driver proof. No code or live changes.
Running — pose-probe training/export done, validation shards and watcher still active. Check paired.json and process status before resuming. Next audit public training grip examples and hard negatives locally, investigate phone-centered visual contact. No consumed test, uploads, recordings, deployment or commits.

### Skeleton required as supporting evidence
Latest user correction supersedes any suggestion to drop skeleton tracking. No mandatory fingers or wrist gate. Single driver phone in either hand. See [[Texting Body Pose]].
Done — optional skeleton measured 40/80 fresh vs 39/80 phone only, 32 vs 30 other-action starts over 0.78389 h. Trained direct-v1 held-object model. Independent CPU ONNX reproduction 36/45 held phones, 5/32 other objects falsely flagged on source-image holdout. No mounted/resting coverage or driver-event proof. Measured 258 texting tests passed, 8 warnings. Ruff and Graphify updated. Uncommitted texting_hold_index, texting_held_fit, texting_held_replay, texting_grip_eval and tests. Separate texting_contact diagnostic excluded from decisions.
Running — PID 9288 .venv-eval scripts/texting_held_replay.py, direct-v1/replay.log and replay.err, resumable by source. Pose-probe watcher 16044 still pending. Check jobs, diffs and both reports before continuing. Verify paired controls and latency. Prioritize explicit resting/mounted negatives and driver event truth. Preserve consumed test lock. No recording, sharing, commits, deployment or live changes.

### External model comparison completed
Read [[Texting Model Transfer]]. No outstanding replay jobs from this experiment. Measured combined classifier plus pose 43/80 and 80.37 proxy false starts/h vs optional pose alone 40/80 and 40.82/h. Reject context multiplier. Direct RISEF ONNX test measured 0/76 Night call or messaging events. Arm INT8 phone localization at input 320 matched 44/160 and 27/160. See transfer-probe for checks and outputs.
Next — prioritize offline UPT hold-phone pair proposals and explicit resting or mounted negative review on approved public sources. Train with detector proposals, preserve upper-body tracking, no required wrist or fingers. Independent possession-event goal open. Read latest diff and resume, preserve test lock, no captures, sharing, deployment or commits.

### Cursor or Claude takeover document
Start with [[RTDMS Phone In Hand - Worker Handoff]]. Research worktree RTDMS-texting, phone/texting-ir, HEAD 0fa0d3a, substantial untracked scripts and tests. No research commits. Last full suite measured 258 passing tests and 8 warnings. Combined pose and context measured 43/80 action events and 80.37 other-action starts/h. Independent possession target unresolved.
Next — perform the read-only preflight in the document, check the current owner and begin work package A, auditing UPT and contact model availability. Do not duplicate work while Cursor or Claude owns a task. No recording, data sharing, live changes or consumed test access. Preserve skeleton as supporting evidence.

### Cursor owns phone-in-hand plan | 2026-12-21
**Cursor (Claude) owns the next task.** Do not duplicate. Plan, web research and user decisions in [[Phone In Hand Plan]]: no new recordings, industry timing (2–5 s hold, alert within 1 s of that), held phone only (lap or mount is negative even with glances).
Running — step 1, a worker replays cached grip-v1 scores with 1/2/3/5 s windows, hysteresis and reset/hold invalid policies, and audits the face-invalid mask. Writes new scripts/texting_timing.py, tests/test_texting_timing.py and D:/rtdms-data/texting-ir-clean/syndd-wide/timing-v1/. Must reproduce the 39/80, 30 false-start control first. Results to [[Phone In Hand Timing]] after independent check. codex_bridge.py (PID 30448) is running; left alone.
Next — verify step 1, then Pi concurrent baseline and public possession labels. No recordings, sharing, live changes, commits or consumed test access.

### Step 1 timing replay verified | 2026-12-21
See [[Phone In Hand Timing]]. Reset 2 s / 80% / 0.25 measured 41/80 action events and 8 other-action starts (10.21/h) vs current 39/80 and 30 (38.27/h). Pre-registered winner hold 5 s / 60% / 0.25 measured 37/80 and 7 (8.93/h). Texting not hidden by the face mask (10.6% untracked ticks). No head pitch cached. Independent rerun byte-identical, 11 tests, ruff clean. Uncommitted scripts/texting_timing.py and tests/test_texting_timing.py.
Next — inventory public IR data on disk for possession labels (step 3). Pi baseline (step 2) needs the user to power the Pi. No recordings, sharing, live changes, commits or consumed test access.

### Research registry added | 2026-12-21 18:40 local
Owner — Cursor (Claude), second session. Research only; does not take over the task owned under "Cursor owns phone-in-hand plan" above. No jobs started, no code, data or model changes.
Done — new [[Phone Holding Model Registry]]: deployed systems, Euro NCAP (checked: gaze-based phone use, guidance 0.05 false alerts/h and 60% TPR, "indicative only"), Netradyne wrist-crop patent (checked), hand-object labellers (Hands23 first, UPT second, Grounding DINO / OWLv2 boxes, Qwen3-VL tie-breaker), Pi runtimes and datasets. Input for Step 3 of [[Phone In Hand Plan]].
Verified — baseline texting suite in .venv: 258 passed, 8 warnings (exit 0).
Open — user decisions given to this session differ slightly from [[Phone In Hand Plan]]: lap/mount negative for this model with gaze toward a resting phone left to fusion later (plan says negative even with glances); about 2 s to the alert (plan says 2–5 s hold, alert within 1 s of that). Reconcile with the user before Step 3.

### Step 1b and inventory verified | 2026-12-21
See [[Phone In Hand Timing]] and [[Phone In Hand Plan]]. Cooldown lowers hits in every row; dropped. Driver split: timing cuts other-action starts 1.7–5× on unseen drivers for 1–2 fewer hits per 40; 10/h budget not reliably held. Head pitch on high-score ticks AUC 0.45 (false-start actions look down more); not used. Inventory: no held/resting/mounted labels or IR phone boxes exist locally; label Drive&Act inner mirror first. All reruns byte-identical or matched. Uncommitted scripts texting_timing_check.py, texting_head_cache.py and tests. Outputs timing-v2, head-v1, inventory-v1.
Next — build held/resting/look-alike labels on Drive&Act inner mirror (step 3). No recordings, sharing, live changes, commits or consumed test access.

### Drive&Act possession labels and first classifier | 2026-12-21
See [[Phone In Hand Plan]] step 3a. 792 Drive&Act inner-mirror frames AI-reviewed (90% overlap agreement): held 287, no phone 233, look-alike 187, unclear 85, resting 0. Current detector with console boxes removed and direct-v1 both measured AUC 0.69. YOLO26n-cls whole-driver-region, leave-subjects-out CV, measured AUC 0.75 [0.70, 0.81]; equal rank average with the detector 0.79 [0.76, 0.84]. Outputs labels-v1/eval and cv-v1. Uncommitted texting_label_propose, texting_label_sheets, texting_label_eval, texting_held_cv(_export) and tests.
Running — SynDD rear-view train-driver label proposals (labels-v2-syndd). Val drivers kept for event replay; test locked. No recordings, sharing, live changes or commits.

### SynDD labels and combined CV | 2026-12-21
See [[Phone In Hand Plan]] steps 3b. SynDD train drivers 799 frames reviewed: held 173, no phone 491, look-alike 30, unclear 105. SynDD texting intervals show a visible phone in only 44/150 frames. Combined CV: Drive&Act rank average 0.85 [0.82, 0.89], recall 0.60 at 10% FP. det_v2d scores on SynDD train drivers invalid (its own training drivers). Classifiers do not transfer between datasets (0.51 / 0.59). Earlier 0.79 rank average corrected to 0.83 (tie handling).
Running — blind (no detector, no boxes) label set on SynDD val drivers, labels-v3-syndd-val. Test locked. No recordings, sharing, live changes or commits.

### Blind SynDD val result | 2026-12-21
See [[Phone In Hand Plan]] step 3c. 600 blind frames, 10 val drivers, 88% reviewer agreement. det_v2d measured AUC 0.96 [0.93, 0.98], shipped 0.40 threshold recall 0.84 at 2.1% false positives, texting recall 0.92 at 10% FP. Whole-region classifier 0.63, dropped. Same detector 0.69 on Drive&Act: camera domain is the main risk. Uncommitted texting_label_syndd_val, texting_held_val and tests. Outputs labels-v3-syndd-val.
Next — user decision on how to check the real car camera. No recordings, sharing, live changes, commits or consumed test access until then.

### Timing rerun with det_v2d | 2026-12-21
See [[Phone In Hand Timing]]. All earlier timing replays used stock COCO YOLO11s, not det_v2d. With det_v2d ONNX at 5 Hz: hold 5 s / 60% / 0.25 measured 45/54 possession events, 4 other-action starts (5.1/h), median 2.4 s; shipped rule approx. 35/54 and 12.8/h. Fisheye det_v2h not better (pt path). det_v2d .pt vs ONNX differ up to 0.21; NCNN on the Pi unverified. Uncommitted texting_timing_possession, texting_det_variants, texting_v2d_cache, texting_v2d_replay and tests. Outputs timing-v3, det-variants-v1, v2d-v1.
Next — check NCNN vs ONNX parity on the Pi; propose the 5 s hold window to fusion behind a flag. No recordings, sharing, live changes, commits or consumed test access.

### Pi NCNN parity | 2026-12-22
Tailscale on the laptop was stuck logged out; starting the Tailscale app fixed it. Pi reached at 100.113.107.122 (uptime 5 min, rtdms-pi-user and dashboard running, untouched). Copied the 600 blind SynDD val crops to /tmp only, scored with the Pi's ~/rtdms-repo det_v2d NCNN FP32 and INT8 (2 threads, live runtime running alongside), then deleted the copy. Both builds measured identical decisions to laptop ONNX at 0.40: recall 0.838, precision 0.952, accuracy 0.932, false positives 2.1%, AUC 0.960. Max score difference 0.05 (FP32) / 0.08 (INT8). Median 52 ms (FP32) / 61 ms (INT8) per 512 px frame; peak 73.6 °C, not throttled. The .pt path is the outlier, not ONNX.

### Live phone demo on the Pi | 2026-12-22 00:33
User asked for a live web demo. **rtdms-pi-user is STOPPED** (one camera). Running instead: ~/rtdms-repo/models/distraction scripts/stream.py --profile pi --weights models/det_v2d_ir_512_ncnn_model --no-rectify --roi full --rotate 180 --no-texting --port 8080 (log ~/rtdms/demo-phone.log; events only in logs/drive_*.jsonl, no video saved). 14–15 fps, detect 49 ms, CPU 73–76 °C. Restore: pkill -f 'scripts/[s]tream.py'; systemctl --user start rtdms-pi-user.

### Demo restarted faster | 2026-12-22 00:39
Pi rebooted around 00:36 and ended the earlier demo; its log ends in null bytes, a hard power cut. Cause not diagnosed. The normal runtime restarted with it. Demo restarted detached with --detect-every 2: 25 fps, rtdms-pi-user stopped. Restore: pkill -f 'scripts/[s]tream.py'; systemctl --user start rtdms-pi-user.

### All-model live demo | 2026-12-22 00:41
Pi demo now runs stream.py with det_v2d phone detector (every 2nd frame), --hybrid call/texting, --held eating/drinking, --drowsiness litert, --mesh --debug. Log ~/rtdms/demo-all.log. Status about 22 fps before a browser connected; page showed 11.7–13.8 fps while viewed. CPU about 78 °C, not throttled. No face in view at the time. Drowsiness not calibrated. rtdms-pi-user still stopped. Restore: pkill -f '[s]tream.py'; systemctl --user start rtdms-pi-user. Do not put that pkill pattern in the same SSH command that launches stream.py.

### Live demo: phone alert without texting | 2026-12-22 00:45
User saw phone alert while texting stayed none. Live samples: phone alert with hybrid action other/normal, texting false, ear and lap null. Pi hybrid.py header says texting = action texting in >= 70% of last 1.5 s and lap phone prob > 0.4; the local copy says texting and the lap check are removed. The phone row only reports that a phone box was seen, not whether it is held. CPU reached 82.6 °C.

### User report on live demo | 2026-12-22 00:48
User wants phone counted only when held in the hand; empty hand at the ear sometimes called a phone call; anything at the mouth called drinking. Pi stopped answering over Tailscale and LAN at 00:49, so no live change. Causes in code: phone row is any phone box; call path B can be confirmed by lip movement; held drinking alert name is always drinking and object score is P(cup)+P(food).

### Local demo rule changes | 2026-12-22
User asked to apply changes locally while the Pi rests, and for phone at ear to remove only the lip rule. Lip confirmation was already off in local scripts/hybrid.py (use_talk=False), so call logic is unchanged. Phone alert now counts only when a visible wrist is next to the phone box (simple_rules.phone_at_hand; stream uses the drinking check's pose wrists). Drinking in held_live now needs P(cup) >= threshold and P(cup) > P(food), so food no longer counts as drinking. 15 tests passed in test_simple_rules and test_call_ear_majority. test_demo_fixes fails with AttributeError in hybrid.py line 120, unchanged by this edit. Uncommitted on phone/texting-ir. Not copied to the Pi.

### Handoff to Claude Code | 2026-12-22
Full record: [[Phone In Hand Session Report 2026-12-22]]. Prompt to give Claude Code: [[Phone In Hand Claude Code Prompt]]. The Pi is resting after getting hot. Local rule changes are uncommitted and not on the Pi.


### Claude Code takeover: review of the local changes | 2026-12-22
Read-only review of the uncommitted changes in [[Phone In Hand Session Report 2026-12-22]]. No code changed, Pi not contacted, nothing committed. The diff (4 files) matches the report.
Failing tests explained — the four `test_demo_fixes.py` failures are older than the 22 Dec changes. A clean copy of HEAD `0fa0d3a` fails the same four; a clean copy of the parent of `6f73a3b` passes all six. That commit (2 Dec, Pi camera crash fix) added an `up.size` check to `scripts/hybrid.py`, and the test's fake `crops` still returns `None`. The runtime is correct; the test stub is stale and should return small arrays.
Bug found in the uncommitted `stream.py` gate — `phone_at_hand` runs per frame after smoothing, so a single missed detection reads as "phone away from the hands" and drops the alert. Simulated 60 s at 25 fps, detector every second frame, wrist always on the phone: at 84% detector recall, 1 alert start became 108; at 90%, 70. The gate also leaves `res.level` unchanged, so the overlay can still show OVERALL: ALERT. Inside `SimpleRules` the check runs before smoothing and does not have this problem, but the live demo does not use that path because its pipeline pose is off.
Wrist rule — a hard wrist gate was measured earlier: other-action starts 30 to 12, but fresh call/texting events 39/80 to 29/80 ([[RTDMS Phone In Hand - Worker Handoff]], item 8). It also contradicts the standing rule in [[Phone In Hand Plan]].
Checks — 17 passed, 4 failed over the three test files, in both venvs. Ruff: 10 findings in the changed files plus `hybrid.py`, none on lines changed on 22 Dec.
Next — user decides the wrist rule. Then move the check before smoothing, add a missed-detection test and fix the test stub. Proposal, untested: reject a phone only when both wrists are visible and both are away from it; missing pose stays neutral.


### Wrist rule decided and applied | 2026-12-22
User decision: reject a phone only when both wrists are visible and both are clearly away from it. A hidden wrist or missing pose never rejects it. This replaces `phone_at_hand` and settles open item 1 of [[Phone In Hand Session Report 2026-12-22]].
Changed (uncommitted, `phone/texting-ir`, not on the Pi) — `simple_rules.py`: `away_from_hands`, applied to each phone box before smoothing. `pipeline.py`: `process(..., kpts=None)` accepts wrists from a pose the caller already runs. `stream.py`: passes the drinking check's last pose; the per-frame gate after smoothing is gone, which fixes the flicker and the stale overall level. `test_demo_fixes.py` stub returns real crops. New tests for either hand, hidden wrist, no pose, resting plus held phone, missed boxes, and the pipeline hand-off. `docs/DETECTOR_V2.md` updated.
Margin — measured on the reviewed SynDD development frames (`labels-v3-syndd-val`) with det_v2d ONNX at 0.40 and YOLO26n-pose ONNX at 320. Of 167 held-phone frames the detector finds 140. The rule keeps 72 at a margin of 0.5 box lengths (the earlier value), 127 at 1.0 and 137 at 1.5. Chosen: 1.5. False boxes on the 334 negative frames go from 7 to 6. The margin was picked on this same development data.
Limit — the benefit on resting phones is unproven. The set has one resting-phone frame and the rule still accepts it. Both wrists scored visible on 165 of 167 held frames, so "hidden" is rarely reported by this pose model.
Checks — full distraction suite 487 passed. Ruff: 8 line-length findings in the touched files, all on older lines. `stream.py` ran on two 25 s SynDD development clips on the laptop with the NCNN models: one unbroken phone alert each. Graphify updated.
Next — when the Pi is available: compare its `hybrid.py` with the local copy, then test phone held, phone in lap or on a mount, empty hand at the ear, food and cup at the mouth.
