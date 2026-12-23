---
title: Eating Model Research 2026-12
date: 2026-12-22
tags: [distraction, eating, research]
status: done
---

# Eating model | ideas and evidence

[[Eating Model Brief 2026-12]] · [[Eating Model Plan 2026-12]] · [[Eating Model Log]] · [[Distraction Subsystem]]

> [!info] Written in two passes
> Part A was written before any past result in this repository was read (22 Dec 2026). Part B is outside evidence. Our own history is judged in the plan, not here.

## Part A. Ideas written before looking back

### What is the task, really?

**What eating looks like from the mirror (judged).** It is a session of minutes, not a pose. Inside it, short bites repeat: hand rises with something in it, the mouth opens just before the hand arrives, contact lasts about a second, the hand drops, then 10 to 30 s of chewing. The food is small, has no fixed shape and is mostly hidden by the fingers. A single frame holds little proof. A minute holds a lot.

**What matters for safety (judged, to be checked against crash studies).** One hand off the wheel, eyes down while unwrapping, and spills. The gaze part is already covered by the face model. So the new information is "one hand is busy for a long time", and food only explains why.

**Three possible targets:**

| Target | Question it answers | Judged difficulty |
|---|---|---|
| T1. Eating, by name | "Is this food?" | Hard. Food is hidden and has no fixed look |
| T2. Intake session | "Is the hand going to the mouth again and again?" | Medium. Time carries the proof, food need not be seen |
| T3. One hand busy | "Is a hand holding something or away from the wheel for long?" | Easier to define, but needs the wheel or the hands in view |

Eating is a mild risk compared with texting, so a delay of 10 to 30 s is acceptable (judged). That allows slow evidence, which the frame-by-frame view of the problem throws away.

### Ideas, by signal

| # | Idea | Signal | New image classifier? | Uses time? |
|---|---|---|---|---|
| 1 | Chewing rhythm: jaw moves at about 1 to 2 Hz with lips closed, unlike speech | Face-mesh landmarks already computed | No | Yes |
| 2 | Hand-to-mouth counter: repeated approach, dwell, retreat | Wrist or hand position against the mouth | No | Yes |
| 3 | Bite timing: the mouth opens a moment **before** the hand arrives. Scratching, yawning and phone calls do not do this | Mesh mouth opening combined with hand arrival | No | Yes |
| 4 | Single-frame classifier on a mouth and hand crop | Appearance | Yes | No |
| 5 | Short-clip video network on that crop | Appearance and motion | Yes | Yes |
| 6 | "Hand holds something" without naming it, minus phone and cup | Hand-object contact | Yes, class-agnostic | Little |
| 7 | Meal-session filter: add up weak evidence over 30 to 60 s with a two-state model | Any of the scores above | No | Yes |
| 8 | Large vision-language model as offline labeller, small student on the Pi | Distilled labels | Yes | Optional |
| 9 | Trigger and verify: cheap hand-near-mouth trigger wakes a heavier image-text model for one shot | Frozen embedding | Frozen, with a linear head | Little |
| 10 | Watch IMU: the Garmin is already on the wrist, and wrist-motion bite detection is an older field than video | Accelerometer | No image at all | Yes |
| 11 | Motion energy around the lower face, no hand detector | Frame differences | No | Yes |
| 12 | One hand busy, replacing eating as the output (T3) | Hands against the wheel zone | Perhaps | Yes |
| 13 | Infrared look of food: wet food absorbs near 940 to 970 nm, skin and paper less so | Raw brightness | No | No |
| 14 | Synthetic data: paste or render food into infrared cabin frames | Training data only | Supports 4 to 6 | No |

Ideas 1, 3, 10 and 13 are the ones the team is least likely to have considered.

### First guess, before evidence

Combine 2, 3 and 1 through 7: count bites, confirm with mouth timing and chewing, and decide on the session. Use appearance (4, 5 or 9) only to separate eating from calling, drinking, scratching and smoking. The weakest points are the hand signal (the hand must be visible at the mouth) and the false-alarm rate, which needs hours of ordinary driving to measure.

What would prove this wrong: mesh landmarks too noisy in infrared, or lost whenever the hand covers the mouth; talking and gum looking like chewing; too few hand-to-mouth moves in public footage to test on.

## Part B. Outside evidence (22 Dec 2026)

Three research workers opened the sources. Full tables with every link are in the shared session notes (`eating-research/datasets.md`, `methods.md`, `risk-products-models.md`). Numbers below are from sources unless marked.

### Findings that change decisions

| Finding | Evidence | Consequence |
|---|---|---|
| Time removes false alarms | 102 people at a table: best single-frame model F1 0.795 with 211 false detections outside gestures; frame network plus LSTM 0.856 with 38 ([Rouast & Adam](https://arxiv.org/pdf/1909.10695), Table IV, checked by the orchestrator) | Classify short sequences, not frames |
| Body, hand and mouth points alone work at a table | Eating F1 86, drinking 75 with 23 points over 6 s ([skeleton model](https://arxiv.org/pdf/2504.10635)) | A model without images is a serious candidate, and nearly free on the Pi |
| Chewing is a weak cue | 0.94 to 2.17 Hz ([EMG study](https://pubmed.ncbi.nlm.nih.gov/21810620/)), so 15 fps is enough (judged). Landmark chew counts were only about 60 % right in [one review](https://www.ebi.ac.uk/europepmc/webservices/rest/PMC9697383/fullTextXML). Nothing found tests it against talking in a car | Use as support, never as the trigger |
| New camera positions break models | Drive&Act infrared: DINOv2 50.7 % on the trained view, 17.8 % on unseen views ([study](https://arxiv.org/html/2407.15605v1)) | Results on public views are a proxy for our camera, not proof |
| Eating is a mild risk | SHRP2 odds ratio 1.8 (1.1 to 2.9), reaching for objects 9.1 ([EU ERSO reprint](https://road-safety.transport.ec.europa.eu/document/download/5244113d-5209-4dd2-998c-1094f0876cd1_en?filename=ERSO-TR_distraction_2026.pdf)). Trucks: 1.01 ([Olson](https://rosap.ntl.bts.gov/view/dot/17715/dot_17715_DS1.pdf)) | Low severity. A few seconds of delay is fine. False alarms cost more than misses |
| Nobody requires it | Euro NCAP 2026 lists eating only as a behaviour whose effect the maker describes ([protocol](https://cdn.euroncap.com/cars/assets/Euro_NCAP_Protocol_Safe_Driving_Driver_Engagement_v1_2_ebce03a443.pdf)) | We may define the event ourselves |
| Products | Motive: visible food, 5 s or more, drinking excluded ([page](https://gomotive.com/blog/ai-eating-detection-dashcam-distracted-driving/)). No vendor publishes an eating accuracy | No external number to compare with |
| Watch route | Wrist-motion meal detection gives about 0.35 false episodes per hour (judged from [Clemson](https://pmc.ncbi.nlm.nih.gov/articles/PMC8869422) totals) but needs minutes, and sees one arm only | Later confirmation signal at best |
| Vision-language labels | Zero-shot models can follow the person instead of the action ([study](https://arxiv.org/html/2601.08467)) | Not used as ground truth |

### Not verified

No source gives false alarms per hour for a video bite detector, or a subject-independent eating accuracy in infrared inside a car. Nobody was found testing "the mouth opens before the hand arrives".
