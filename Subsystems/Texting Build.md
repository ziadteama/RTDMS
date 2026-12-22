# Astra | Cursor build book

Read [Research.md](Texting%20Research.md) for the model, evidence labels, definitions, tests and recording-blocked release decision. Phases run in order, one worker session per phase. Names below are proposed paths relative to `models/distraction`. Astra supplies the research file and previous approved notes with each task. Resolve mapped files before pasting. Adapt paths once if existing conventions differ. Commands specify interfaces to build, not existing verified commands.

### Operating rules

Astra checks `git status --short`, preserves unrelated work, and uses an available `phone/<topic>` branch such as `phone/texting`. No automatic commit, push, external sharing, installation on the Pi or deployment. Save local checkpoints. Commit code and sanitized documentation only when separately authorized. Keep local.json, private labels, data, weights, caches, progress and run outputs outside tracked files. Use an ignored local config path or replace local.json in commands with its absolute private path. Config contains approved paths, splits, training settings, tool paths, artifact directory and dry-run launch details. Introduce each required config key with validation in its owning phase.

Each block is a standalone Cursor prompt given the named inputs. Run commands from the mapped module root in the project environment. Run repository-wide checks from their mapped root. Use isolated laptop environments for training and runtime tests. Keep the load harness free of training dependencies. Treat nonzero exits, missing assets and skipped required tests as open issues. For long labeling, training or benchmarking, save a cursor at each complete batch, fold, epoch or run. A session may launch a resumable job. Astra waits for the required evidence before accepting. Do not silently reduce scope.

**Handoff rule.** If Cursor stops or exhausts usage, Astra reads the last private note, saved job state, `git status --short`, `git diff`, `git diff --cached` and untracked task files. Rerun checkpoint checks, verify hashes and resume the same phase from the first unfinished step. Reuse completed results. Do not restart, skip or duplicate a running job. Resolve failures and record a new checkpoint. When Cursor returns it receives the next task after Astra accepts this one.

Every note includes branch, phase, timestamp, changed paths, input and artifact hashes, last successful command, failing command, exact resume cursor and Done / Next / Open. Never include images, personal data or raw inference traces. Save notes outside the repo. At acceptance Astra independently reruns the listed tests, verifies saved job evidence with the same configuration, checks the diff against the allowlist and signs off the phase-specific checklist. For hardware and locked tests reuse verified completed runs, never repeat them just to inspect results.

## 1. Map interfaces

Depends on the supplied brief only.

**Human.** Confirm proxy, freshness, nuisance budget and latency interpretation.

```text
Cursor task — Map interfaces
Goal and inputs
Read the brief and find the actual reader, face validity, watchdog, distraction, fusion, timing, test and deployment entry points. Trace invalid frames to fusion. Identify model packaging and safe dry-run hooks.
Read Research.md and approved notes for project constraints.
Touch only docs/interfaces.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Record real paths, signatures, clocks, default feature state, full-suite and Pi launch commands. Document existing privacy sinks and how to disable them. Resolve aliases used below to exact paths.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Caller map saved
Next — Verify paths and baseline suite
Open — actual failures, pending inputs and resume cursor.

Acceptance
No guessed APIs. Record baseline failures and missing replay support. Do not edit runtime.

Proof commands
git diff --check
python -m pytest -q
python -m ruff check .
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Map interfaces.
Next — Implement time and quality rules after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Compare map with actual callers. Confirm tests are safe offline.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 2. Implement time and quality rules

Depends on Map interfaces.

**Human.** None

```text
Cursor task — Implement time and quality rules
Goal and inputs
Use the research pseudocode and actual validity contract. Work on synthetic scalar sequences only.
Read Research.md and approved notes for Map interfaces.
Touch only rt/state.py, tests/test_state.py.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Write boundary tests first. Implement reset, generation invalidation, finite checks, timestamp windows, support expiry, hysteresis and typed output. Reject future, duplicate, late and reversed samples. Use explicit empty state.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Failing rule tests saved
Next — Implement and rerun state tests
Open — actual failures, pending inputs and resume cursor.

Acceptance
First sample works. Invalid face, edge, loss, timeout, gap and exceptions clear state. Held scores cannot advance dwell. Frame-rate changes preserve seconds.

Proof commands
python -m pytest -q tests/test_state.py
python -m ruff check rt/state.py tests/test_state.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Implement time and quality rules.
Next — Prove scheduling and load harness after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Inspect exact boundaries, delayed stale completion, and recovery. No alerts or training imports.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 3. Prove scheduling and load harness

Depends on Implement time and quality rules.

**Human.** Identify safe existing service test mode.

```text
Cursor task — Prove scheduling and load harness
Goal and inputs
Use interfaces map and fake slow backend. No live model integration yet.
Read Research.md and approved notes for Implement time and quality rules.
Touch only rt/worker.py, lab/load.py, tests/test_worker.py.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Build bounded latest-only worker with monotonic timestamps, owned crop lifetime and watchdog. Add synthetic all-branches load mode and aggregate metrics allowlist. Test hung, failed and slow inference.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Fake backend and scheduling tests saved
Next — Add metrics and privacy checks
Open — actual failures, pending inputs and resume cursor.

Acceptance
No caller blocking or unbounded queue. Invalidations cannot revive old work. No file or network media sink. Harness refuses unverified full-stack configuration.

Proof commands
python -m pytest -q tests/test_worker.py
python -m lab.load --self-test
python -m ruff check rt/worker.py lab/load.py tests/test_worker.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Prove scheduling and load harness.
Next — Audit data and splits after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Inspect thread shutdown, stale jobs, memory ownership and telemetry allowlist.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 4. Audit data and splits

Depends on Map interfaces.

**Human.** Obtain approved existing datasets and usage terms locally. No uploads.

```text
Cursor task — Audit data and splits
Goal and inputs
Use official activity ZIP and audit_labels.py from the report. Read permission records. No video needed here.
Read Research.md and approved notes for Map interfaces.
Touch only lab/manifest.py, tests/test_manifest.py, docs/data.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement CSV grouping and checksums. Check split identities, shared sessions, overlap and missing labels. Define label schema, source rights, exclusions and external holdouts. Keep paths and identifiers private.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Archive counts and test fixture saved
Next — Verify partition integrity and rights
Open — actual failures, pending inputs and resume cursor.

Acceptance
Reproduce cited counts or explain release drift. Test leakage and unknown labels. Block unauthorized sources. No automatic downloads.

Proof commands
python -m pytest -q tests/test_manifest.py
python -m lab.manifest --audit --config local.json
python -m ruff check lab/manifest.py tests/test_manifest.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Audit data and splits.
Next — Pilot visibility and labels after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Check annotation groups against audit. Verify split integrity, rights and no media tracked.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 5. Pilot visibility and labels

Depends on Audit data and splits.

**Human.** Review existing clips locally and adjudicate ambiguity. Repeat bounded batches with a private cursor until labels complete.

```text
Cursor task — Pilot visibility and labels
Goal and inputs
Use approved train and validation streams, annotation schema, project face code and proposed geometry.
Read Research.md and approved notes for Audit data and splits.
Touch only lab/labels.py, tests/test_labels.py, docs/pilot.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement local label validation and ROI transforms. Review a varied pilot. Count usable windows with oracle spatial support and real face gating. Report widths, occlusion and uncertain boundaries. Never open locked test for tuning.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — ROI geometry and label fixtures saved
Next — Run pilot coverage report
Open — actual failures, pending inputs and resume cursor.

Acceptance
Round-trip boxes through padding. Distinguish invisible positives from unknown labels and empty negatives. Report feasibility or stop expensive labeling.

Proof commands
python -m pytest -q tests/test_labels.py
python -m lab.labels --pilot --config local.json
python -m ruff check lab/labels.py tests/test_labels.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Pilot visibility and labels.
Next — Build event evaluator after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Check actual NIR, driver-side orientation, no stored crops, hidden cases retained. Hold scaling if ceiling fails.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 6. Build event evaluator

Depends on Implement time and quality rules, Audit data and splits.

**Human.** Approve event matching semantics.

```text
Cursor task — Build event evaluator
Goal and inputs
Use timeline schema and fusion map. Inputs are synthetic traces and an actuator-free fusion adapter.
Read Research.md and approved notes for Implement time and quality rules, Audit data and splits.
Touch only lab/evaluate.py, tests/test_evaluate.py.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement chronological matching, negative exposure, latency, coverage and grouped uncertainty from Research.md. Add known-answer cases for carry-in, repeated alerts, no negatives, misses and unknown regions.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Metric fixtures saved
Next — Wire fusion replay and verify counts
Open — actual failures, pending inputs and resume cursor.

Acceptance
No future samples. One hit per episode. Preserve continuous history. Mark unsupported full replay explicitly. No actuator, network or live camera.

Proof commands
python -m pytest -q tests/test_evaluate.py
python -m lab.evaluate --self-test
python -m ruff check lab/evaluate.py tests/test_evaluate.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Build event evaluator.
Next — Train cheap controls after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Recompute fixture by hand. Confirm null periods remain in recall denominator.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 7. Train cheap controls

Depends on Pilot visibility and labels, Build event evaluator.

**Human.** Provide approved pretrained weights locally.

```text
Cursor task — Train cheap controls
Goal and inputs
Use approved development split and locked training settings. Windows laptop only.
Read Research.md and approved notes for Pilot visibility and labels, Build event evaluator.
Touch only lab/data.py, lab/baseline.py, tests/test_baseline.py, lab/requirements.txt.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement seeded grey loader, consistent sequence transforms and B and D baselines. Pin training dependencies separately. Run synthetic smoke then a train-only fit with validation reporting. Save optimizer, random state, manifest hash and local weights.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Loader tests and dry run saved
Next — Resume controls and save validation metrics
Open — actual failures, pending inputs and resume cursor.

Acceptance
No train/test crossover, invalid pose guessed or raw media logged. Compare nuisance, recall and timing availability. Missing labels cannot count as negatives.

Proof commands
python -m pytest -q tests/test_baseline.py
python -m lab.baseline --smoke
python -m lab.baseline --config local.json --resume
python -m ruff check lab/data.py lab/baseline.py tests/test_baseline.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Train cheap controls.
Next — Train spatial model after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Verify split hashes, negatives, frozen held-out set and restart equivalence.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 8. Train spatial model

Depends on Train cheap controls.

**Human.** Review hard negatives in approved training data only.

```text
Cursor task — Train spatial model
Goal and inputs
Use approved contact labels, loader and A specification. Laptop only.
Read Research.md and approved notes for Train cheap controls.
Touch only lab/spatial.py, rt/decode.py, tests/test_spatial.py.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement shared backbone, multiscale heads, masked losses and deterministic peak decoding. Overfit synthetic mini-batch. Fit pilot. Mine train-only confusers, then resume full training if validation supports it.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Smoke checkpoint and decoder fixtures saved
Next — Resume model and report localization slices
Open — actual failures, pending inputs and resume cursor.

Acceptance
Check finite gradients, masked unknowns, empty scenes, overlapping contact and tiny boxes. Report held-out development performance by width and obstruction.

Proof commands
python -m pytest -q tests/test_spatial.py
python -m lab.spatial --smoke
python -m lab.spatial --config local.json --resume
python -m ruff check lab/spatial.py rt/decode.py tests/test_spatial.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Train spatial model.
Next — Fit and select temporal scorer after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Verify consistent map coordinates, no hard second gate, real validation failures documented.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 9. Fit and select temporal scorer

Depends on Train spatial model, Build event evaluator.

**Human.** Resolve tradeoff only if budget was unspecified.

```text
Cursor task — Fit and select temporal scorer
Goal and inputs
Use driver-grouped training predictions, pose snapshots, B and D controls and development timelines.
Read Research.md and approved notes for Train spatial model, Build event evaluator.
Touch only lab/select_model.py, rt/score.py, tests/test_score.py, docs/selection.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Generate out-of-fold predictions with resumable fold jobs. Fit logistic coefficients. Sweep thresholds and dwell only on validation. Compare no-pose and spatial ablations. Freeze model choice, preprocessing, coefficients and cutoffs before test.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Fold hashes and causal tests saved
Next — Resume folds and lock selection
Open — actual failures, pending inputs and resume cursor.

Acceptance
Future edits cannot affect earlier scores. No held-out driver in own training fold. Apply same nuisance policy. If none qualifies record no-go.

Proof commands
python -m pytest -q tests/test_score.py
python -m lab.select_model --config local.json --resume
python -m ruff check lab/select_model.py rt/score.py tests/test_score.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Fit and select temporal scorer.
Next — Export and verify NCNN after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Check chronology, calibration provenance, fair comparison and frozen selection.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 10. Export and verify NCNN

Depends on Fit and select temporal scorer.

**Human.** Install approved local conversion binaries. Check weight distribution rights.

```text
Cursor task — Export and verify NCNN
Goal and inputs
Use selected checkpoint and approved train-only calibration stream. Laptop only.
Read Research.md and approved notes for Fit and select temporal scorer.
Touch only lab/export_model.py, rt/backend.py, tests/test_export.py, docs/export.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Implement static FP32 and INT8 conversion, reproducible tool versions, artifact manifest and parity runner. Compare validation tensors, decisions and event metrics. Exercise corrupt or mismatched model failure.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Float parity and graph checksum saved
Next — Calibrate and test quantized variant
Open — actual failures, pending inputs and resume cursor.

Acceptance
Pass Research.md parity limits or retain eligible float backend. Verify actual quantization, no unsupported layers, no test calibration, no training imports in runtime.

Proof commands
python -m pytest -q tests/test_export.py
python -m lab.export_model --config local.json --verify
python -m ruff check lab/export_model.py rt/backend.py tests/test_export.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Export and verify NCNN.
Next — Integrate disabled path after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Check pixel normalization exactly once, memory assumptions, hashes and null on failure.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 11. Integrate disabled path

Depends on Export and verify NCNN, Prove scheduling and load harness.

**Human.** Confirm mapped deployment target and safe dry-run mode.

```text
Cursor task — Integrate disabled path
Goal and inputs
Use exact existing entry points mapped earlier and verified bundle.
Read Research.md and approved notes for Export and verify NCNN, Prove scheduling and load harness.
Touch only rt/adapter.py, tests/test_adapter.py, mapped distraction caller, mapped config and packaging list only.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Add default-off adapter to the single reader. Use existing fusion fields. Handle loss watchdog and nonfatal model failure. Exercise synthetic full-stack sink including simultaneous call and drinking paths. Provide rollback by disabling feature.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Adapter and integration tests saved
Next — Connect default-off caller and compare baseline
Open — actual failures, pending inputs and resume cursor.

Acceptance
Disabled behavior unchanged. Enabled path publishes exact types per tick. No second capture, frame persistence, alert logic, runtime torch or new services.

Proof commands
python -m pytest -q tests/test_adapter.py
python -m pytest -q
python -m ruff check rt/adapter.py tests/test_adapter.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Integrate disabled path.
Next — Measure full-stack cost after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Inspect diff for face scheduling, fusion ownership, privacy and rollback.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 12. Measure full-stack cost

Depends on Integrate disabled path.

**Human.** Run on authorized Pi with services available and actuators isolated. Verify privacy and thermal setup.

```text
Cursor task — Measure full-stack cost
Goal and inputs
Use approved Pi dry-run launcher and synthetic load hooks with real model inference. Cost only.
Read Research.md and approved notes for Integrate disabled path.
Touch only lab/load.py, tests/test_load.py, docs/cost.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Validate counters on laptop first. Run matched baseline and loaded protocol from Research.md on Pi. Force conditional branches in memory. Refuse incomplete stacks. Save only aggregate speed, CPU, memory and temperature. Restore disabled state.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Harness tests and workload settings saved
Next — Complete matched runs and compare caps
Open — actual failures, pending inputs and resume cursor.

Acceptance
Report full-load results or mark blocked. No frames, video, scores, classifications or accuracy collection on Pi. No hardware success claim on simulation alone.

Proof commands
python -m pytest -q tests/test_load.py
python -m lab.load --config local.json --paired --aggregate-only
python -m ruff check lab/load.py tests/test_load.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Measure full-stack cost.
Next — Locked evaluation and disposition after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Last command only on Pi. Verify service coverage, real inference, peak memory, face floor and full-run slowdown.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## 13. Locked evaluation and disposition

Depends on Measure full-stack cost, Integrate disabled path.

**Human.** Review limitations and approve research disposition only.

```text
Cursor task — Locked evaluation and disposition
Goal and inputs
Use frozen release candidate, held-out existing public timelines, measured aggregate delays and actual fusion sink on laptop.
Read Research.md and approved notes for Measure full-stack cost, Integrate disabled path.
Touch only lab/evaluate.py, tests/test_evaluate.py, docs/decision.md.
Leave other files, face logic, fusion policy and alerts unchanged.
No new recordings. No stored runtime imagery. No cloud. Pi checks are cost only.
Use pytest for each rule and keep PyTorch off Pi. Save locally, no commits.

Steps
Freeze hashes and test manifest. Replay once per predeclared condition. Save resumable per-session aggregate statistics privately. Report all project metrics, uncertainty, excluded labels, external results and gates. Never tune on these results.

Checkpoint A
Save partial files and test evidence. Write the private note in this form.
Done — Lock hashes and replay cursor saved
Next — Finish untouched sessions and decision report
Open — actual failures, pending inputs and resume cursor.

Acceptance
Separate component, proxy, confirmed behavior and hardware evidence. Missing data means inconclusive. Keep live texting off regardless of public outcome.

Proof commands
python -m pytest -q tests/test_evaluate.py
python -m lab.evaluate --config local.json --locked --resume
python -m pytest -q
python -m ruff check lab/evaluate.py tests/test_evaluate.py
git diff --check

Checkpoint B
Save finished files, evidence and relevant artifact hashes.
Done — list passed checks and outputs for Locked evaluation and disposition.
Next — Astra final review and disabled-state verification after acceptance.
Open — list unresolved issues or explicitly write none. Stop for Astra.
```

**Astra review**
- [ ] Check denominators, confidence, timing, costs and risk register. Any change after test requires a new independent holdout.
- [ ] Verify acceptance evidence, privacy, checkpoint notes and scope before advancing.

## Future work blocked until recording permission

* Obtain explicit institutional and participant approval, data handling terms, purpose, retention and deletion rules. This plan grants none.
* Only after approval, validate actual unmirrored mirror-camera coverage, usable face windows, phone scale, edge distortion, occlusion and day/night IR. Use safe parked or simulator scenarios. Never ask a driver to text on public roads.
* Gather consented target-domain positives and long natural negative sessions under the approved protocol. Separate people and vehicles across tuning and locked validation. Independently annotate onset and intent where possible.
* Reassess whether literal composition is identifiable. Recalibrate or retrain on approved development data only. Validate actual end-to-end recall, nuisance hours, alert latency and availability on untouched target sessions under separately approved conditions.
* Review fleet-use rights, safety and rollback before any live activation. Preserve the original Pi restrictions unless explicitly changed.


