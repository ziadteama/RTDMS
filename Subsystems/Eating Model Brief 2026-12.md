---
title: Eating Model Brief 2026-12
date: 2026-12-22
tags: [distraction, eating, handoff, prompt]
status: brief
---

# Eating model | brief for the orchestrator

[[Distraction Subsystem]] · [[Project Log 2026-11]] · [[Enhancement Research 2026-12]] · [[Agent Guide]]

> [!important] The path is open
> The user wants new ideas, not only a continuation: "maybe it's a bad path". Everything tried so far may be the wrong approach. Treat the old work as one candidate that has to earn its place. A plan that throws all of it away is acceptable if the evidence supports it.

## Goal

Tell reliably when the driver is eating, on the Raspberry Pi 5, from the car's infrared camera, with few enough false alarms that fusion could use it.

Deliver, in this order: deep research, an implementation plan, then the working model with honest results.

## Roles

| Role | Who | Does |
|---|---|---|
| Orchestrator | Claude Code, Opus 5.6 (the main session) | Frames the problem, sets the research questions, judges ideas, writes the plan, writes worker briefs, reviews every diff, re-runs every check, owns all conclusions |
| Workers | Sonnet 5.6 subagents (Agent tool, `model: "sonnet"`) | Research one question, build one part, run one experiment |

- The user explicitly asked for these workers.
- At most two workers at a time. Never two on the same files. Only one GPU training job at a time (RTX 4060 Laptop, 8 GB).
- Each worker gets a self-contained brief: the question or part, the files, what done looks like, the checks to run, and the rules below. Use the `faithful-brief` skill.
- A worker's "done" is a claim. The orchestrator opens the diff and re-runs the check itself.

## Skills and documentation

Pick what fits each phase: `faithful-brief`, `find-skills`, `graphify`, `astra-research`, `anthropic-skills:deep-research`, `ponytail`, `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `dataviz` for charts, `obsidian-markdown` for notes. Load the ones that apply; do not load everything.

Check version-sensitive APIs against the installed version and the official documentation (Ultralytics, NCNN, ONNX Runtime, PyTorch, MediaPipe and so on). Read `CLAUDE.md`, `Agent Guide.md` and `.cursor/rules/` before changing code.

## Phase 1. Think before looking back

Do this **before** reading any past result in this repository. This order avoids being pulled toward the old path.

Read only this brief down to "Phase 2", plus the hardware facts: Raspberry Pi 5 with 8 GB, CPU only in practice, a wide-angle infrared camera (grayscale) at the rear-view mirror, one driver, face mesh already running.

1. Question the task itself. What does eating look like from this camera? Which part matters for safety: the hand off the wheel, the eyes off the road, or the food? Would "hand repeatedly to the mouth" or "one hand busy" serve the driver better than "eating"?
2. Come up with at least eight clearly different approaches. Differ in the signal, not only in the network. Include some that need no new image classifier, some that use time instead of single frames, and at least two that nobody on the team is likely to have considered.
3. Send workers to research outside sources: papers from the last few years, driver monitoring products, Euro NCAP, intake and bite detection research from outside driving, small video models, vision-language models used offline as labellers, synthetic data, self-supervised learning, public datasets and their licences. Prefer primary sources. Open every page that is cited.
4. Write the ideas and evidence down before moving on.

## Phase 2. Now read the history

Only after Phase 1 is written. Check each claim in the files; these are pointers, not proof.

| Tried | Result | Where |
|---|---|---|
| Food boxes over the mouth (`det_v2d` rule) | 0 of 19 eating clips | `docs/task6-fair-eval`: `models/distraction/docs/tasks/fair_eval/results.md`, section 2.6 |
| Repeated hand to mouth plus chewing rule | 1 of 20 on test | `models/distraction/docs/OVERNIGHT_REPORT.md`, "Rule B" |
| Temporal model B (3 s of face and box features) | 0 of 19 | same results file, section 2.7 |
| GRU over hand-at-mouth crops | 13 of 19, 9.43 false alarms per hour, mostly yawning | section 2.6 |
| `held_food3` food class | 0 of 19 in the fair evaluation. 7 of 20 at 82 false alarms per hour in the live rule | section 2.6, [[Distraction Subsystem]] |
| `models/eating` MobileNetV3, v2 to v6 | v2: 14 of 19 at 104.77 false alarms per hour. v3: 3 of 19 at 9.43. v6: 1 of 19 at 3.14 | section 2.9. Code on branch `phone/eating-mnv3`, outputs in `models/eating/` in the main checkout |

What the history suggests, to be tested and not assumed:

- In SynDD's mirror view the food is almost never visible. Object detection may be hopeless in this view, or only in this dataset.
- **Corrected 22 Dec:** Drive&Act does hold true infrared eating videos on this disk (see [[Eating Model Plan 2026-12]]). The older text: the fair evaluation says there is no true infrared eating data on disk. On 22 Dec `D:/rtdms-data` held `eating/v2`, `public/roboflow`, `public/syndd` and `raw/ebdd`; other sets named in old configs may be gone. List what exists before planning around it.
- The old training environment `C:/Users/youss/venvs/rtdms-train` is missing. `.venv` and `.venv-eval` in `RTDMS-texting` exist; do not change them.
- The product drinking check now ignores food on purpose (decision D54), so eating is not detected today.
- The 19 or 20 eating clips per split are too few for firm conclusions.

Then compare the Phase 1 ideas with the old approaches in one table: expected benefit, evidence, data needed and whether it exists, Pi cost, effort, and what result would kill the idea. Look for the shared cause of the failures (data, view, labels, metric or method) before choosing.

## Phase 3. Implementation plan

Write `Subsystems/Eating Model Plan 2026-12.md` in the main checkout. It holds:

- The definition of an eating event, when an alert should start, and what must not trigger it: yawning, talking, singing, hand on face, drinking, phone at the ear, scratching, smoking, reaching.
- The chosen approach, one backup, and the rejected ideas with reasons.
- Data: sources, licences, sizes, splits by driver, and how labels are checked.
- Cheap experiments first. Two or three small probes, each with a pass or stop rule set beforehand, before any long training run.
- An evaluation that is fixed before training: a development set, and an untouched final set used once. Report events caught, false alarms per hour and delay, with the clip and hour counts and confidence ranges.
- Targets agreed for this project: recall at least 85 %, F1 at least 0.85, at most 5 false alarms per hour (`results.md`, top). Aim for 2 per hour. If the evidence says these are out of reach, say so and propose honest ones.
- Pi budget and how it joins the existing drinking and phone checks.
- Work packages with files, dependencies, checks and what done looks like.

Show the user a short summary of the plan, then **carry on with the work without waiting**, unless one of the stop points below applies.

## Phase 4. Build

Run the probes, choose on evidence, then train, export, integrate behind a flag that is off by default, test and document. If a probe fails its stop rule, switch to the backup and record why. "Eating cannot be done reliably with this camera and the available data" is an acceptable result if it is well supported, with what would change it.

## Stop and ask the user

- **Before downloading** any dataset or model: one grouped list with source, licence, size and purpose. The user handles any sign-up, licence form or access request.
- Before recording anyone, uploading data, or sending images to an online service.
- Before connecting to the Pi. It overheated on 22 Dec and the user decides when it is available.
- Before committing, pushing or merging.
- Before eating is allowed to raise a real alert.

## Rules

- Public or already local data only. No new recordings.
- Do not tune on SynDD test clips. They have been used for comparison many times, so they are a regression check and not fresh proof. Do not open `D:/rtdms-data/texting-ir-clean/syndd-wide/lock.json` or that test split.
- Processing stays on the device. No cloud at run time.
- Models give scores and quality. Fusion decides on alerts. Bad input gives false or null, never a guess.
- The face model keeps at least 15 fps on the Pi with everything running. See `.cursor/rules/pi-performance-pipeline.mdc`.
- Training packages stay out of the runtime. Load pickled weights only with `torch.load(weights_only=True)`.
- Follow `.cursor/rules/git-branching.mdc`. Leave uncommitted work and other worktrees alone, including `RTDMS-texting`.
- Outputs and datasets go under a new folder in `D:/rtdms-data/`, never in git. Do not overwrite `D:/rtdms-data/eating` or `models/eating/runs`.
- Mark every number as measured, taken from a source, or judged.

## Records

Keep a dated checkpoint log in `Subsystems/Eating Model Log.md` in the main checkout, so another session can continue. Update the project overview and journal as the user's global instructions require.
