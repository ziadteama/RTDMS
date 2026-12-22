# RTDMS | Phone in hand — Cursor and Claude takeover

Snapshot of the shared Windows workspace on 21 December 2026, local machine date. This file is a standalone handoff. Start with the prompt. The research review, measurements, implementation plan and recovery instructions follow. No video, weights or private credentials are embedded.

## Paste this into Cursor or Claude with this document attached

> Take ownership of RTDMS phone-in-hand research as the senior computer vision and edge ML engineer. Read this entire handoff and the local AGENTS.md. Work in C:/Users/youss/projects/RTDMS-texting on phone/texting-ir. Use the original RTDMS tree for reference and vault notes. Preserve untracked work and all previous results. Do the read-only preflight below before running jobs. Coordinate with the scheduled follow-up through the vault.
>
> Our target is a driver holding a phone in either hand, including passive holding and calls. Keep upper-body skeleton tracking as supporting evidence. The first assignment is a reproducible study of available human-object interaction models and a verified public-data label inventory. Specifically check UPT, 100DOH, DAOS and newer releases for actual obtainable weights, rights, explicit phone contact, camera transfer and runtime. Compare what is available against our measured failures. Deliver a decision and a small runnable offline proof where permitted. Then continue through the work packages in order, recording progress after each checkpoint. Do not just hand back a plan.
>
> Respect all constraints below. Never open the consumed SynDD test for model selection. Do not count carry-ins, present action labels as possession truth, or claim success from a still-image score. No new recordings, media uploads, live changes, deployment or commits. If you cannot access the local workspace, report that limitation, do the public literature and model-card work, and provide exact proposed patches or commands without inventing results. Keep handoffs brief and evidence linked.

## What success means now

**Status — research only.** There is no validated phone-in-hand detector ready for the Pi. The earlier assignment was texting. The user narrowed it to possession, then explicitly retained body skeleton tracking. These decisions supersede the old task in the research brief, older prompts, action labels and plans. Keep the original approaches for comparison.

| Real scene | Desired possession label |
|---|---|
| Driver holding the phone while looking forward, typing, reading, taking a picture or calling | Positive, including either side and a stationary phone |
| Phone supported by a mount, console, seat or lap, briefly touched without being held | Negative when the support is clear |
| Empty hand near ear, wheel grip, cup, bottle, remote, food or wallet | Negative when no phone is held |
| Hand and phone occluded, support ambiguous or unusable image | Unknown, never count as a clean negative |
| Passenger cases | Deferred. This study assumes a single driver |

**One key distinction.** A phone detector finds an object. A possession model determines whether a hand supports it. A skeleton provides arm location and movement. Gaze and intention are separate. Do not require eyes down, finger landmarks or both wrists. A nearby wrist cannot establish possession. Temporally consistent movement helps during pickup and release. A stationary held phone remains positive.

### Nonnegotiable project constraints

- Fixed rear-view-mirror camera looking back and down. NoIR grayscale in day and night conditions. Grayscale RGB-source proxies differ from true NIR. Record the true modality and actual view for each experiment.
- Raspberry Pi 5 CPU only. Ignore the AI HAT. Maintain at least 15 face frames/s with all models active. Local exported runtime only, no PyTorch on the Pi, cloud inference or media sharing. Laptop GPU is available for training. Do not assume its performance transfers.
- Only permitted existing public data for now. No recordings of anyone, no new personal footage, no frame/video dumps. Never upload imagery to Cursor, Claude, web services, hosted notebooks or experiment trackers. Keep approved source media local, process in RAM, persist only approved metadata, metrics and derived model artifacts. Do not expose datasets to workspace indexing.
- Pi checks may measure speed, CPU, memory and temperature only, without storing frames or video. No live alerts, commits, deployment, destructive cleanup, modifying the original pipeline or changing system protections.
- Fusion owns alert decisions. Existing adapter contract is `texting` boolean and `p_texting` float or null. Invalid input resets state to false/null. Body processing may continue in shadow mode during face loss. Keep existing face-validity and adapter rules. Use explicit internal names for possession research. Mapping calls into the old texting field could duplicate alerts or change their meaning. Resolve this with fusion owners before any integration.
- Project target is **at least 80% fresh-event recall on independent drivers with explicit possession labels**. False starts/hour, latency, coverage and Pi cost must accompany it. No acceptable false-start or delay limit has been agreed. Freeze these before independent testing. No single score establishes readiness.
- Numbers in experiment sections below are local measurements or calculations from them unless labeled otherwise. Thresholds and training choices are experimental settings. Counts in filenames, versions, actions and paths are identifiers. Quantities in papers and model cards are attributed to the linked sources.

## Workspace and safe restart

| Location | Use |
|---|---|
| `C:/Users/youss/projects/RTDMS-texting` | Isolated research worktree. Git branch `phone/texting-ir`. Last observed HEAD `0fa0d3a` was an unrelated app commit. |
| `C:/Users/youss/projects/RTDMS` | Original checkout. Read production code here and append project notes under `Subsystems`. |
| `C:/Users/youss/projects/RTDMS/models/distraction/docs/TEXTING_RESEARCH_BRIEF.md` | Read the entire original brief for system facts. Apply the newer objective above. |
| `D:/rtdms-data/texting-ir-clean` | Isolated data and results, including `driveact`, `syndd`, `extra` and `syndd-wide`. |
| `D:/rtdms-data/public` | Existing public SynDD and Roboflow sources. Verify each source's usage terms before expanding. |
| `D:/rtdms-data/texting-ir-clean/syndd-wide` | Main experiment root, called $out below. Preserve all earlier outputs. |

At handoff, Git reported **120 untracked entries** in short status, including generated directories. A clean diff is insufficient. No research commits were made. A remote checkout or patch of tracked files alone will omit scripts and tests. Do not switch branches, reset, clean, stash, pull over work, stage or bulk copy private data. Make future experiments in new named directories. The vault and data live outside the research worktree.

**Coordination:** The local hourly Codex follow-up was active at inspection. No matching research Python job was seen. The earlier training and replay watchers have finished. Historical PID instructions are stale. Check again. Before any long run write the owner, exact files, job name, start time and output folder in `Texting Handoff.md`. Respect a current owner, inspect logs and confirm the process before taking over. Do not launch duplicate training. The user can pause the scheduled follow-up in Codex while another tool owns the project. Do not assume this happened.

### Read-only preflight and tests in Windows PowerShell

Run from the existing worktree, keeping the same shell for subsequent commands. If local policies require Graphify, use the graph before source search. Use the wiki when present. Do not build a missing graph with paid calls without approval.

~~~powershell
$root = 'C:/Users/youss/projects/RTDMS-texting'
$base = 'C:/Users/youss/projects/RTDMS'
$vault = "$base/Subsystems"
$out = 'D:/rtdms-data/texting-ir-clean/syndd-wide'
$py = "$root/.venv/Scripts/python.exe"
$ev = "$root/.venv-eval/Scripts/python.exe"
Set-Location $root
git status --short --branch
git log -1 --oneline
git diff --stat
git ls-files --others --exclude-standard -- models/distraction/scripts models/distraction/tests
Get-CimInstance Win32_Process | Where-Object {
    $_.Name -in @('python.exe','ffmpeg.exe') -and $_.CommandLine -match 'texting|syndd|driveact'
} | Select-Object ProcessId,Name,CreationDate
if (Test-Path 'graphify-out/graph.json') {
    & "$HOME/.local/bin/graphify.exe" outline models/distraction/scripts/texting_held_replay.py
}
Get-Content "$vault/Texting Handoff.md" -Tail 25
Get-Content "$base/models/distraction/docs/TEXTING_RESEARCH_BRIEF.md"
Set-Location "$root/models/distraction"
$env:PYTHONPATH = 'src;scripts;../../fusion/src;../face/src'
& $py -m pytest tests/test_texting_grip.py tests/test_texting_held_fit.py tests/test_texting_held_replay.py -q
& $py -m pytest (Get-ChildItem tests/test_texting*.py).FullName -o addopts="" -q
Get-Content "$out/grip-v1/optional-pose.json"
Get-Content "$out/direct-v1/replay.json"
Get-Content "$out/pose-probe/paired.json"
~~~

Last verified suite before this document measured **258 passing tests, 8 warnings**. Recheck locally. The training interpreter is $py. Use $ev for CPU ONNX and LiteRT replay. Windows Application Control blocked NCNN in the laptop experiment. Existing local pose weights were exported to ONNX. Do not bypass security controls. NCNN parity remains unknown. Run the installed Graphify executable with `update .` at the worktree root after code changes, per AGENTS.md.

## What happened, in order

1. **Original live system.** The team brief reports frequent false phone classifications on actual IR. Its historical fixed below-chin check detected 18/41 texting clips. Ordinary sitting triggered call predictions in 34/50 historical samples. These are team results, not new recordings. Live texting was disabled. The current Pi camera arguments include `--no-texting`, `--hybrid`, `--held` and `--no-detect`. Missing Face Mesh does not turn every worker off. The phone report is withheld, the hybrid action path needs a face, and the drinking path has a pose fallback. Do not generalize its highest-confidence person fallback to identity.
2. **Fresh public data.** Rebuilt a separate SynDD A1 mirror pipeline while preserving older work. Measured 138 source videos and driver groups of 47 train, 10 validation, 10 formerly held out, 2 quarantined. The early lower-cabin pilot created 35,418 training and 7,674 validation crops. After trimming, the validation classifier missed 954/1,012 positive frames. These are historical counts, not instructions to persist more frames.
3. **Drive&Act remained in scope.** The center-mirror NIR archive passed the local integrity check. Measured 30 videos, 29 with usable midlevel labels. The spatial pilot had 7/15 validation interactions at native input, 8/15 after reducing and enlarging the image. Only 2 validation drivers. Broad phone interaction cannot prove continuous holding.
4. **Wider SynDD view and locked evaluation.** The earlier texting-only model reached 23/40 fresh events on validation. The once-held-out result was 20/40 fresh, although an alert was active in 27/40. There were 74 false counts including carry-ins over 0.7425 labeled negative hours, or 99.66/h. That test is consumed. Do not reopen it, regenerate its crops, tune on it or inspect individual errors. Use the reported aggregate only.
5. **Localization and training trials.** In a matched development comparison the auxiliary phone head retained 23/40 fresh starts and reduced false counts from 43 to 39. A strong separate phone requirement cut false counts to 11 but gave 20/40 fresh starts. Error reweighting worsened matched fresh false starts from 80 to 98 with fewer hits. Other studies included overlapping intervals, out-of-fold mining, pose geometry, regional ablations, sequence loss and face-acquisition timing. See the evidence map below for details.
6. **Night IR.** On public dashboard IR development, the temporal training control produced 24/38 new texting detections and 11 false starts. Reducing dwell from the experimental 0.39 s to 0.19 s gave 33/38 but 35 false starts. This exploratory result exceeded 80% on that proxy only. Pair training and upper-image blur did not improve the trade. Never report this as the possession target.
7. **Skeleton experiment.** Among 1,596 sampled points with invalid face after earlier acquisition in the same Night clip, the single-person pose probe found at least one complete arm on 1,028 (64.4%) and both on 431 (27.0%). These are joint availability statistics. No identity or action accuracy follows. The pose model exposes per-frame shoulders, elbows and wrists. Verified continuous driver tracking across occlusion remains a separate engineering task.
8. **Objective change.** Calls moved from hard negatives for texting to positives for held-phone use. A hard wrist gate cut measured other-action starts from 30 to 12 but cut fresh call/text events from 39/80 to 29/80. In some videos no valid wrist geometry was available on any phone candidate. Optional pose gave 40/80 and 32 other-action starts. An exploratory finger-landmark probe ran separately. The user wants body skeleton tracking and a simple phone-in-hand decision. No mandatory finger check.
9. **Direct held-object classifier.** Trained a frozen MobileNetV3 Small backbone with a linear head on public V-COCO object-centered grayscale crops, grouped by source image. Measured 283 training objects, 77 validation objects in 70 validation images. CPU ONNX reproduced 36/45 held phones and 5/32 other objects mistaken for phones. This 80% is a still-object score using correct boxes. It lacks resting phones and independent driving events. Applied to real detector proposals, the extra score increased false starts sharply.
10. **External research.** Tested downloaded ONNX models and compared published driver systems. Full findings are included below. The working hypothesis is that object visibility, crop quality, explicit support labels and domain mismatch are more important than another round of threshold tuning. This remains a hypothesis.

## Code and evidence map

Paths below are relative to the worktree unless marked otherwise. Look up files with Graphify. Review the original checkout before drawing conclusions about what is live.

| Area | Files and artifacts |
|---|---|
| Production contracts | `pi/src/rtdms_pi/sources.py`, `models/distraction/scripts/stream.py`, `hybrid.py`, `held_live.py`, `models/distraction/src/rtdms_distraction/pose.py`, `texting.py`, `fusion/src` |
| Data, masking, clock and scoring | Under `models/distraction/scripts` read `texting_raw.py`, `texting_wide_data.py`, `texting_wide_masks.py`, `texting_wide_eval.py`, `texting_events.py`. The wide pipeline masks timestamps. Preserve empty positives, ambiguous intervals and source-clock alignment. |
| Phone, Night and mining | `texting_phone_replay.py`, `texting_phone_trainset.py`, `texting_phone_head.py`, `texting_phone_audit.py`, `texting_mined_eval.py`, `texting_night_dense.py`. Prior runs under `phone-v1`, `phone-head`, `mined-v1`, `night-dev`. |
| Pose | `texting_arm_features.py`, `texting_mirror_clips.py`, `texting_pose_collect.py`, `texting_pose_trial.py`. See `pose-probe/paired.json`, `night-counts.json`. Do not import collector scripts without checking main guards. |
| Possession diagnostics | `texting_grip.py`, `texting_grip_eval.py`, `texting_contact.py`, `texting_hold_index.py`, `texting_held_fit.py`, `texting_held_replay.py`. Tests in `models/distraction/tests/test_texting_*.py`. |
| Reusable evidence | `grip-v1/action-proxy.json`, `optional-pose.json`, `label-audit.json`, `direct-v1/pairs.json`, `held-object.onnx`, `held-object.json`, `replay.json`, `transfer-probe`. The stored held classifier is an auxiliary experiment only. |
| Keep locked | `$out/lock.json`, `$out/large/test-final.json`, earlier model directories and all consumed test data. Historical scripts may have test switches or overwrite fixed output names. Inspect before executing. |

## Next research assignment — give this section to a research worker

**Question to resolve:** Which obtainable model or combination can distinguish a supported phone from a held phone in grayscale mirror video while retaining arm tracking and the face budget? Aim to disprove a candidate quickly before spending GPU time. The following are open investigations, not completed findings.

1. **Real deployments.** Find studies on naturalistic driving and deployed driver-facing systems. Start with FHWA SHRP2, Motive and commercial DMS technical documentation. Separate observed features from undocumented architecture. Record camera position, IR illumination, steering side, participants, simulated vs real road, scenario scripting, day/night coverage and obscured hands. Trace citations back to the original evaluation. Look for frame-to-event logic and actual false starts per hour.
2. **Models and weights.** Investigate UPT, QPIC, GEN-VLKT, 100DOH, DAOS/AOR-Net, lightweight hand-object interaction detectors, Arm ONNX, MobileNet3D distillation and recent AI City entries. Search [CVF](https://openaccess.thecvf.com/), [arXiv](https://arxiv.org/), [Hugging Face](https://huggingface.co/models), [GitHub](https://github.com/) and author pages. Search strings include “driver holding phone mirror near infrared contact”, “hand portable object contact offset detection”, “HICO hold cell phone V-COCO agent role pretrained”, “driver phone mount pickup release naturalistic”, “in cabin object action distillation single view” and “Raspberry Pi 5 CPU ONNX phone detection benchmark”. Search newer citations and negative results. Record access date.
3. **Acquisition audit.** For each candidate verify the paper, actual file URL and revision, model card, hash, class mapping, required preprocessing, output shape, weights and dataset licenses separately, gating, dependencies, export operator support and memory. Record unavailable links as unavailable. Prefer trusted, data-only exported formats. Do not run unreviewed remote code, load untrusted pickles or bypass downloads, licenses or platform protections. A paper with no obtainable weights is a design reference.
4. **Ground truth.** Find datasets annotating support, hand-to-object association and pickup/release times. Audit official annotations for Drive&Act, SynDD, 3MDAD, DMD, DAOS, V-COCO, HICO-DET and other public hand-object corpora. Check each modality is actually downloadable. Separate “phone present”, “phone held”, “looking at phone”, “calling”, “reaching” and “placing”. Missing person annotations are not evidence of an empty hand. Never borrow published precision from an unrelated task.
5. **Evidence table.** Write one row per artifact with direct primary links and matching dates. Include how the authors built it, how it tracks over time, what can be reused, what cannot be transferred, false alarms, overlap with our data and the cheapest falsification experiment. Mark every figure measured locally, cited, estimated or an experimental setting. Include contradictory results. Prefer the model that performs best under our controls, regardless of the model name.
6. **Decision.** Rank candidates as direct exported runtime, offline annotation teacher, initialization weights, useful method only, or reject. Recommend one path and explain what finding would reverse it. Include exact commands and a reproducible local score report. Stop short of claiming independent success when contact labels are absent.

Useful additional starting points are [QPIC](https://github.com/hitachi-rd-cv/qpic), [GEN-VLKT](https://github.com/YueLiao/gen-vlkt), [HICO-DET official project](https://umich-ywchao-hico.github.io/), [AI City data and evaluation](https://www.aicitychallenge.org/2024-data-and-evaluation/), [AI City team code](https://github.com/NVIDIAAICITYCHALLENGE/2024AICITY_Code_From_Top_Teams) and [the original Drive&Act paper](https://openaccess.thecvf.com/content_ICCV_2019/html/Martin_DriveAct_A_Multi-Modal_Dataset_for_Fine-Grained_Driver_Behavior_Recognition_in_Autonomous_Vehicles_ICCV_2019_paper.html).

## Worker queue — one bounded session per task

The following filenames, policies for new diagnostics and tests are proposed. They do not exist yet unless another worker has created them. Reconcile before writing. Prefix new outputs with a fresh experiment ID under $out. Never overwrite a prior report. Only touch named research files, corresponding tests and vault notes. No production wiring. All tasks can proceed without new recordings unless an external resource genuinely needs permission.

### A. Reconcile state and audit pretrained candidates
**Depends on** preflight. **Owner** research worker. **Files** new vault note `Phone Holding Model Registry.md` and a local machine-readable model registry in the new output directory. Read existing transfer scripts and hashes first. Complete the investigation above. Save the source inventory before any download. Then verify weight compatibility on a synthetic input or approved public training image. No need to redownload completed ONNX trials.

**Accept when** a second worker can reproduce the artifact and preprocessing, and each candidate has an evidence-backed role. Distinguish release availability from a linked repository. Review with `Get-FileHash -Algorithm SHA256 <local-model-path>` after replacing the placeholder. Human action only for terms or access that require it. Continue other sources in parallel if a gate is closed.

### B. Build a trustworthy possession benchmark
**Depends on** A's data audit. **Files** proposed `scripts/texting_possession_manifest.py`, `tests/test_texting_possession_manifest.py`, metadata only. Inventory existing approved public training media by driver, source, camera, session, frame clock and annotation quality. Check duplicate subjects and derivative clips across sources. Never repurpose already inspected development or consumed test as independent. Define one continuous event per uninterrupted grip even across an ear-to-lap move or hand transfer unless released. Track uncertain transitions separately. Include a phone on a mount, resting on a lap, hand approaching, brief touch, genuine pickup, sustained hold and release. Tag which negatives actually contain a phone.

**Checkpoints** save label guide, split hashes and blinded review list first. Then save validated interval rows with evidence provenance, excluded durations, disagreement records and masks. A human reviewer may verify approved public material locally when necessary. Do not request personal recordings. If no human verification is available, isolate explicit source labels and leave uncertain items unknown. Automated predictions may prioritize review, never certify the benchmark.

**Accept when** tests reject overlapping drivers, unknown-as-negative, impossible time intervals and unverified labels in evaluation. Run `& $py -m pytest tests/test_texting_possession_manifest.py -q`. Report the number of independent drivers and hours remaining. Zero is a valid finding.

### C. Evaluate hand-object teachers without installing them on the Pi
**Depends on** A and training-only records from B. **Files** proposed `scripts/texting_hoi_probe.py` and paired tests. Start with UPT if release and rights are verified. Use the subject-object pair, hold verb and cell phone object for the same detection. Compare a contact detector plus independent phone box association. Preserve separate confidence for object class and relation. Record unknown when either is ambiguous. Test driver crop, full frame and real detector proposals separately. No finger requirement.

**Checkpoints** save model hash and one smoke test before batch processing. Then save only allowed predictions, timings, failure breakdown and manifest hashes. **Accept when** the worker demonstrates a held cup, phone on a support and wrist occlusion cannot silently become positive due to a class or box mapping error. Run `& $py -m pytest tests/test_texting_hoi_probe.py -q`. No human action except optional annotation review.

### D. Train a compact student against real detector proposals
**Depends on** verified training labels and A–C. **Files** proposed `scripts/texting_possession_fit.py`, associated tests and versioned export. Use laptop GPU only for training. Match deployment preprocessing. Start with the existing small image backbone and a phone-centered crop with context. Distinguish phone vs lookalike and held vs supported. Use hard negatives from training drivers only. Include true boxes, detector errors and jittered crops. Omit uncertain supervision. Preserve driver-balanced sampling. Compare against an identical training budget without teacher signals. Fit calibration on development drivers only. Save seed, code revision, untracked-file hashes, splits, optimizer state, epoch and class counts.

**Accept when** CPU ONNX output matches the training reference on real public and synthetic inputs under a tolerance defined before comparison. Check class order, scale, letterbox, invalid values and confidence calibration. Run `& $py -m pytest tests/test_texting_possession_fit.py -q`. Runtime must not import PyTorch. No deployment.

### E. Integrate skeleton support in offline replay
**Depends on** D. **Files** proposed `scripts/texting_possession_replay.py` and tests. Reuse existing upper-body detections. Maintain shoulder-relative coordinates, elbow/wrist visibility, timestamps and short movement history. Use optional wrist/phone motion agreement and candidate location. Missing pose must have a neutral effect. Use a full-view recovery path for unseen joints. No prior score may survive invalid input or create an alert on reacquisition. Do not infer phone presence from a pose, and do not suppress genuine stationary possession. Keep continuous state across action boundaries within a source; reset at source changes and invalidity.

**Checkpoints** reproduce the phone-only control from cache before comparing context and pose. Save per-driver and per-negative-type counts before aggregate metrics. Compare detector only, detector with object context, detector with pose, and both. Keep data, timing and fusion rules identical. Diagnostics must isolate proposal misses, contact mistakes, face losses, temporal rejection and carry-ins.

**Accept when** `& $py -m pytest tests/test_texting_possession_replay.py -q` passes with synthetic invalid timestamps, detector loss, face loss, no joints, stationary holds, support changes, source resets, unknown gaps and carry-ins. Reject an apparent improvement that merely trades unacceptable false starts for more hits.

### F. Evaluate once and assess CPU feasibility
**Depends on** B–E, a genuinely independent set and a frozen protocol. Before any independent run write the operating threshold, cadence, masks, model and split hashes, false-alarm limit, delay criterion and stopping rule. Do not consume a new holdout if the team has not defined acceptable false alarms. Continue development-only profiling in the meantime. New benchmark access must never reopen the old SynDD test.

- **Fresh recall** equals held intervals with a new fusion onset divided by all verified held intervals. Keep confirmed positives even if the model abstains. Report active-at-start coverage separately. Count only transitions from inactive to active inside the interval.
- **False starts per hour** equals new starts in verified negative intervals divided by the sum of their labeled seconds / 3,600. Exclude unknown spans from exposure. Report detector availability and a second rate for negatives containing an actual unheld phone. Compare historical rates only under the same convention.
- **Delay** equals first eligible start time minus the annotated onset. Report median, tail, missed count and fraction of all positives detected promptly. Never credit a carry-in as zero latency. Use source time, not inference time. Report counts and uncertainty by driver. Separate true continuous replay from isolated clips.
- **Pi checks** use only authorized, nonrecording workload methods with every model enabled. Measure throughput, CPU, memory and temperature. Verify sustained face minimum and prevent queue backlog. Do not evaluate images or collect model scores on the Pi. If hardware is unavailable, record unverified status and external reference estimates separately.

**Review** run the full test command in preflight, inspect actual output, and compare the locked manifest and model hashes. Save the report and keep all live alerts off. The user must separately authorize any future deployment or change of interface.

## Resume protocol and ownership

At the start of each task read the latest vault checkpoint, inspect changed and untracked files, active processes, partial outputs and experiment hashes. At each meaningful boundary save files and test results. Use this note format in `C:/Users/youss/projects/RTDMS/Subsystems/Texting Handoff.md`.

~~~text
Local timestamp / owner / work package / status
Done — changed files, output root, inputs and hashes, measured evidence.
Verified — exact commands, exit status, counts, failures and limitations.
Running — process, log, last complete shard, resume command, or none.
Next — one executable action and its acceptance check.
Open — unknowns, permissions or genuinely blocked work.
~~~

If Cursor stops or reaches its usage limit, Astra or Claude reads that note and the actual diff including untracked files, reruns the focused checks, and finishes the same task from the last valid checkpoint. Never restart the whole experiment, bypass a failed check or skip the remaining review. When Cursor is available again, give it the next bounded task. Do not commit without explicit permission.

## Future work blocked until restrictions change

- Verify the team's own camera view, IR illumination, night glare, wheel occlusion, phone size, seat position and body diversity using authorized project-camera media only after recording permission. No current task depends on it.
- Once authorized, collect independent held vs resting and mounted-phone transitions, ear calls and lookalikes in a safe controlled setting. Never ask anyone to perform distracting activities on public roads.
- Validate users and camera conditions not represented by public data. Passenger disambiguation stays deferred. Resolve the possession vs historical texting contract and duplicate call alert semantics before integration. A favorable research metric never authorizes live deployment.

## Historical vault map

All notes are under `C:/Users/youss/projects/RTDMS/Subsystems/`. Prefer the latest user objective and the latest dated evidence over historical instructions.

| Note | Contents |
|---|---|
| Texting Research.md, Texting Build.md | Initial research, phases and historical task framing |
| Texting Results.md, Texting Spatial Pilot.md | Fresh crop generation, Drive&Act and early control results |
| Texting Mirror Evaluation.md | Previously published aggregate of the consumed mirror test |
| Texting Phone Trial.md, Texting Driver Mining.md | Detector, mining, grouped Night IR, loss and timing trials |
| Texting Body Pose.md | Missing-face evidence, skeleton, contact, held-object work |
| Texting Model Transfer.md | Full external benchmark reproduced below |
| Texting Handoff.md | Working journal, ownership and latest checkpoint |

---

## Research appendix — reviewed sources and model trials

## Phone in hand — external model trials and research

**Decision** Keep RTDMS's existing upper-body pose in parallel. Give priority to a small phone detector trained on our permitted public cabin images and a separate check for whether the visible phone is supported by a hand. Use UPT to propose training examples on the laptop if its weights pass review. None of the downloaded models passed a direct replacement test. Do not ship the current score multipliers.

The outcome is visible possession in either hand, including at the ear or while facing ahead. A supported phone on a mount or lying on a seat is negative. Ambiguous grip or loss of required input is unknown. Preserve face-invalid false/null and fusion ownership. A wrist alone cannot establish possession. Passenger handling is outside this trial.

Numbers in results are local measurements or calculations from measurements. Model names, file paths and activity IDs are identifiers. Settings are design choices. Published figures are labeled by source. The 80% fresh event recall target and 15 fps face minimum are user requirements. No Pi measurements in this note.

### What real systems reveal

- [FHWA's naturalistic driving research, printed pages 4–5](https://highways.dot.gov/sites/fhwa.dot.gov/files/FHWA-HRT-24-078.pdf#page=10) is the closest match to the camera geometry. Researchers used HRNet to find the person and estimate joints. The mirror position obscured the left wrist and elbow more often than the right shoulder and elbow. The plotted recall is for keypoints grouped by activity. It cannot substantiate phone event recall. Use the better-observed arm when available and retain a full driver view when the pose is weak.
- [Motive's deployed AI dashcam](https://helpcenter.gomotive.com/hc/en-us/articles/6175145148061-Mobile-Device-Usage-Events) covers near-face, in-hand and lap cases. It documents scenarios without disclosing model internals. A phone resting in the lap must remain a separate negative under our narrower target.
- [DAOS and AOR-Net](https://arxiv.org/abs/2601.11990) use action and object information together in a multimodal cabin dataset. Borrow the idea of selecting the relevant object for each action. Use the same phone evidence across calls, passive holding and typing. I did not verify a downloadable Pi-ready checkpoint.
- [AI City driving-action solution](https://github.com/IceIce1ce/aicity_2024_driving_action) includes VideoMAE training. [Drive&Act distillation project](https://github.com/calvintanama/qd-driver-activity-reco) links MobileNet3D and RGB I3D models and training configurations for teacher-to-student transfer. These are action-recognition resources. If temporal motion proves necessary, use the offline model to guide a small student. Live inference must use present and past observations only.

### Which artifacts to use

| Candidate | What it gives us | Decision |
|---|---|---|
| [UPT, HICO-DET and V-COCO checkpoints](https://github.com/fredzzhang/upt) | Person-object pairs and actions including holding. Intersect hold with the cell phone category for the same object. | First choice for an offline annotation assistant. Check crops manually for occlusion and hand contact. Never accept predictions as independent truth. Unverified on local IR. |
| [100 Days of Hands detector](https://github.com/ddshan/hand_object_detector) and [paper](https://cs.nyu.edu/~fouhey/2020/100DOH/hands.pdf) | A pretrained hand/contact and associated object detector. It can localize a hand interacting with a portable object without requiring every fingertip. | Second offline option. Requires matching the associated object with a phone detector. A cup also qualifies as a portable object. |
| [Arm YOLO26n INT8](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | Downloadable ONNX, generic COCO phone boxes. | Tested. Keep as a speed reference. Train from the corresponding upstream trainable weights before export. Blind reuse misses many phones. |
| [RISEF YOLO11s classifier](https://huggingface.co/RISEF/yolov11s-driver-phone) | Downloadable ONNX, RGB driver crop, calling and texting merged into phone use. | Tested and rejected unchanged on our IR development view. |
| [maco018 YOLO26 classifiers](https://huggingface.co/maco018/in-car-distraction-yolo26) | State Farm classifier with a stated subject-disjoint split, including a nano variant. | Useful baseline protocol. Only PyTorch weights listed when checked. No explicit grip or resting labels. No untrusted pickle loaded. |
| [IndUSV phone detector](https://huggingface.co/IndUSV/yolov8n-mobile-phone) | Small phone detector weights. | Secondary option for box transfer after provenance review and safe export. Cannot establish a grip by itself. |

RISEF, Arm and maco018 list AGPL-3.0. Check each model's terms and underlying dataset terms before redistribution. Code licenses alone do not establish checkpoint or media permissions. All tests stayed local.

### Direct tests using exported models

#### Night IR transfer

[RISEF release](https://huggingface.co/RISEF/yolov11s-driver-phone/tree/d1234abd00f5a826012b94d68db3f8f4038419de/weights) verified by SHA-256. The publisher reports 99.91% validation top-1 on its source task. That is an image metric. We used the published resize and normalization with the existing square-root corrected [3MDAD Night IR2](https://sites.google.com/site/benkhalifaanouar1/6-datasets) dashboard image repeated across channels. This view differs from the mirror. The ONNX graph already outputs probabilities.

Measured 19 drivers, 304 clips, 5,544 sampled frames. All 1,346 frames in 76 call or messaging clips were below 0.50 phone score before applying face validity. At the project's experimental 0.25 high, 0.15 low and 0.39 s dwell, face-masked fresh starts were 0/38 call and 0/38 messaging clips. Only 827 of those frames had valid face input. The model missed even before face filtering at its own decision boundary. Zero false starts in 190 other-action clips over an estimated 0.1924 sampled hours, no hit latency defined. GPS and taking a picture were excluded because of possible phone use. One start in those excluded clips. Clip resets and estimated 5 Hz timing prevent interpreting this as an uninterrupted driving rate. Do not tune thresholds to rescue this model on this data.

#### Generic phone localization

Measured on deterministic positive-box samples from [DMS Project](https://universe.roboflow.com/himanshis-workspace-eaqo0/dms_project-uoj4y/dataset/2) and [ADMS Final](https://universe.roboflow.com/lable-hhkbv/adms_final_3-gzvfv/dataset/1), labeled CC BY 4.0 in local manifests. Grayscale conversion, repeated channels, aspect-preserving padding. Design thresholds were phone confidence at least 0.25 and box intersection-over-union at least 0.50 with the sampled annotation. Each column contains 160 positive examples. The two sources may label different extents. No negatives, phone-grip truth or temporal metrics in this test.

| Download | DMS matched | ADMS matched | Published Pi 5 median | Estimated share of a 200 ms sample period |
|---|---:|---:|---:|---:|
| [320 FP32](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | 45 | 25 | 37.356 ms | 18.7% |
| [320 INT8](https://huggingface.co/Arm/yolo26n-320-int8-onnx-raspberrypi5) | 44 | 27 | 36.831 ms | 18.4% |
| [480 INT8](https://huggingface.co/Arm/yolo26n-480-int8-onnx-raspberrypi5) | 51 | 28 | 88.090 ms | 44.0% |
| [640 INT8](https://huggingface.co/Arm/yolo26n-640-int8-onnx-raspberrypi5) | 57 | 26 | 166.050 ms | 83.0% |

Arm reports four CPU threads. Estimates divide the cited median by 1,000 ms / 5 samples per second. This is wall-time occupancy, not CPU utilization. At the largest size, only an estimated 34 ms per sampling period remains if serialized. Face frames are due every 66.7 ms. Even the smallest candidate needs concurrent profiling. Arm's reported speed advantage from INT8 at the smallest size is slight. In an additional measured test, supplying the true box center for a half-width square crop at 320 INT8 gave 45 and 18 matches. Simply zooming in failed to give consistent improvement.

### What changed in our own replay

Measured continuous SynDD mirror development on 10 drivers, 20 videos, 80 call or message events, 0.78389 labeled other-action hours. Only new starts count. Action labels cannot confirm actual possession. Repeated development use excludes independent claims.

| Rule | Fresh events | Other-action starts | Starts/h | Median / p95 hit latency |
|---|---:|---:|---:|---:|
| Phone detector | 39/80 | 30 | 38.27 | 0.8 / 8.8 s |
| Optional skeleton | 40/80 | 32 | 40.82 | 0.8 / 6.6 s |
| Held-object classifier added to detector | 46/80 | 67 | 85.47 | 0.9 / 4.0 s |
| Classifier and optional skeleton | 43/80 | 63 | 80.37 | 0.8 / 4.0 s |

Reject the context multiplier. It amplified some incorrect phone candidates. The measured 36/45 held-phone still-image success used ground-truth boxes. That bypassed detection errors. For the separate legacy texting-only experiment, image, arm and combined scores produced 25, 23 and 24 fresh hits respectively out of 40. Their other-action start rates were 87.48, 108.26 and 60.15 per labeled hour. Calls were negatives there. Keep that experiment separate.

### Recommended build order

1. Use the [V-COCO roles](https://github.com/s-gupta/v-coco) and [HICO-DET labels](https://github.com/fredzzhang/hicodet) for supervised transfer. Locally measured 538 hold-phone pairs but only one explicit no-interaction phone pair in HICO training. The 632 COCO candidate boxes with no person annotation are unverified. Review actual supports before promoting any negative. Include phones resting on laps, mounted phones touched briefly, cups, remotes and empty hands near the ear. Avoid image-source shortcuts by balancing settings and camera views.
2. Prioritize [Drive&Act inner-mirror NIR](https://driveandact.com/) for camera transfer. Local training metadata audit found 84 phone interactions, 53 placement/movement, 50 retraction and 49 reach annotations. Use them to find release and pickup boundaries. Verify held, resting and unknown intervals independently. [DMD's release notice](https://github.com/Vicomtech/DMD-Driver-Monitoring-Dataset) says the current distribution has removed IR and depth. Do not budget for those streams.
3. Train on detector proposals as well as correct boxes. First classify phone vs lookalike, then classify support by a hand vs resting or unknown. Include jitter and missed proposals. Keep the existing shoulder, elbow and wrist track as optional context, with visibility flags and phone-relative motion over time. Never suppress a stationary held phone merely because it is still. No mandatory fingers, no duplicate pose model. An unobserved wrist is missing evidence. Do not replace it with a negative label.
4. Compare the same frozen proposals with and without interaction features. Split by driver before training. Select the operating point using fresh recall at a fixed false-start budget and report misses, observation coverage, negative hours, median and tail delays. A new independent set with explicit holding labels is required to verify 80%. The consumed SynDD test stays closed.
5. Export only accepted students. Profile on the actual Pi with face, existing pose, other models and fusion active. Preserve at least 15 face fps. Only measure throughput, CPU, memory and temperature. No frame or video storage. Invalid input remains false/null. Fusion owns alerts.

### Reproducibility

Laptop research folder D:/rtdms-data/texting-ir-clean/syndd-wide/transfer-probe has the checks, hash-pinned ONNX artifacts and numeric results. Use the RTDMS-texting models/distraction working directory and .venv-eval with PYTHONPATH set to src;scripts;../../fusion/src. Run check_night.py, check_arm.py, check_arm480.py, check_arm640.py and check_oracle.py there by absolute path. Use the existing approved public data. The other reports are direct-v1/replay.json and pose-probe/paired.json. See [[Texting Body Pose]]. No model was installed into the live pipeline.
