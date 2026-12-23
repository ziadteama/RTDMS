---
title: "Enhancement Research 2026-12"
tags:
  - research
  - backlog
  - models
  - simulation
  - mobile-app
status: proposal
updated: 2026-12-22
---

# Enhancement Research 2026-12

↑ [[Home]] | [[Open Items and Next Steps]] | [[Project Log 2026-11]] | [[MVP Readiness]]

What could be improved or added in the models, the simulator, the phone app and the parts that join
them. This is a proposal only: no code was changed, nothing was run on the Pi, and nobody was
recorded.

**How to read the claims**

- **Measured**: a number or behaviour from this project (a test, an evaluation, or the code itself).
- **Source**: a published document, linked. "Search summary only" means the page itself was not opened.
- **Judgement**: my opinion. All rankings, effort sizes and risks are judgement.

**Effort**: *small* = one component, no new data or hardware. *Medium* = two or more components, a
contract change, or a proper evaluation. *Large* = training, volunteers, or new hardware.

## Summary

The models are mostly in place. The biggest gains now come from **using signals the system already
has**, fixing the parts that raise false alarms, and producing evidence that the whole system helps a
driver. A new neural network is not the first thing to build.

| Rank | Idea | Type | Effort | Needs the Pi? | Why it ranks here |
|---|---|---|---|---|---|
| 1 | [[#X1 Attention and drowsiness rules in fusion]] | Enhancement | Small | No, until the final check | The early "getting tired" state is computed and then ignored; face lost while the eyes are shut raises nothing |
| 2 | [[#M1 Replace or retune the drinking check]] | Fix | Small to medium | Only to confirm | 20.95 false alarms/h, and it now sounds the buzzer |
| 3 | [[#X2 Pi reliability and a measured budget]] | Fix | Medium | Yes | 82.6 °C, repeated reboots, a dead camera thread that looks healthy |
| 4 | [[#X3 Send the phone's speed to the Pi]] | New | Medium | Only to confirm | Alerts fire when parked, and the look-away limit is the same at every speed |
| 5 | [[#M2 Bring the held phone into fusion]] | Enhancement | Medium | Yes | Today only calls reach the driver as phone alerts |
| 6 | [[#S1 Volunteer study in the simulator]] | New | Large | Optional | Turns the demo into evidence for the report |
| 7 | [[#M3 Tell looking down from closed eyes]] | Enhancement | Medium | Only to confirm | Root of both false drowsiness and false "look at the road" |
| 8 | [[#A1 Check-in before driving and rest-stop prompt]] | New | Small to medium | No | Sleep loss is a strong, cheap risk signal |
| 9 | [[#A2 "This alert was wrong" and a clear reason]] | Planned, not built | Small | No | Gives a real false-alarm rate per alert type |
| 10 | [[#X4 Tell the driver when monitoring is not working]] | New | Small to medium | Only to confirm | A blocked camera is silent today |

**Start with rank 1.** It can be built and tested on the laptop with the existing fusion tests and
simulator, costs almost no CPU, and later work (speed, held phone, volunteer study) builds on it. Rank 2
can run beside it. Rank 3 comes first as soon as the Pi is back in use.

## Models

### M1 Replace or retune the drinking check

> [!success] Built 22 Dec, not yet run on the Pi
> IR-4 on two crops, cups and bottles only. Results: [[Distraction Subsystem]].

**Problem.** The Pi uses the `held_food3` classifier for eating and drinking. Since D52 (see
[[Project Log 2026-11]]) its result raises a repeated buzzer, and in the simulator it also slows the
car and moves it right. A false alarm is now expensive.

**Evidence**

- **Measured** on the 276-clip SynDD test set (branch `docs/task6-fair-eval` only,
  `models/distraction/docs/tasks/fair_eval/results.md`):

| Drinking model | F1 | Recall | False alarms/h |
|---|---|---|---|
| `held_food3`, as on the Pi | 0.653 | 0.889 | 20.95 |
| IR-4 cup model | 0.914 | 0.889 | 1.05 |
| `det_v2d` box rule | 0.941 | 0.889 | 0.0 |
| Temporal model B on `det_v2d` | 0.971 | 0.944 | 0.0 |

- **Measured**: the 0.5 threshold in `models/distraction/models/held_v1/held_params.json` was chosen
  for IR-4 and reused for `held_food3`. The comment at `models/distraction/scripts/held_live.py:36`
  says the `held_food3` sweep used 0.95.
- **Measured**: a matte black flask scored about 0.29 and was missed in the live demo
  ([[Open Items and Next Steps]]).

**What to do**

1. On the laptop, score three options with the live crop code and the same rules: `held_food3` with its
   own threshold, IR-4, and the `det_v2d` drink rule. Choose settings on the validation drivers only.
2. Ship the winner. IR-4 weights exist in the `RTDMS-held-object` worktree and take the same size crop,
   so the CPU cost should be about the same (**judgement**).
3. If M2 puts `det_v2d` back on the Pi, reuse its drink box, so one detector serves both jobs.

**Risk.** The live crop was changed after IR-4 was trained, so a plain swap may do worse than the table.
This SynDD test set has already been used for comparison, so treat it as a regression check, not as fresh
proof. It is separate from the locked phone test split, which must stay closed.

**Success.** At most 2 false alarms/h with recall of at least 0.85 on the same clips, and the plastic
bottle still detected on the Pi.

### M2 Bring the held phone into fusion

> [!success] Built 22 Dec, off by default, not yet run on the Pi
> Points 2 to 4. The live check (point 1) is still open. Results: [[Distraction Subsystem]].

**Problem.** The product path runs with `--no-texting --no-detect` (`pi/src/rtdms_pi/sources.py:138`), so
a phone held in the hand never raises an alert; only calls do. The detector work in
[[Phone In Hand Plan]] is not connected to the driver yet.

**Evidence**

- **Measured** ([[Phone In Hand Timing]], development data only):

| Window / share of frames / score | Held-phone events caught | False starts/h |
|---|---|---|
| 5 s / 60 % / 0.25 | 45 of 54 | 5.1 |
| 5 s / 60 % / 0.50 | 44 of 54 | 1.3 |
| 3 s / 80 % | 44 of 54 | 2.6 |

- **Measured**: the detector takes 52 ms (FP32) or 61 ms (INT8) per frame on the Pi, measured alone.
- **Measured**: on Drive&Act, a different cabin, AUC falls from 0.96 to 0.69–0.75. Transfer to our camera
  is unproven.
- **Source**: one vendor-funded test of commercial dash cams used phone alerts after 5 s
  ([[Phone Holding Model Registry]]).
- **Source**: Euro NCAP scores phone use through repeated glances toward the phone, including the lap,
  knee and mounted positions
  ([Driver Engagement v1.2, July 2026](https://cdn.euroncap.com/cars/assets/Euro_NCAP_Protocol_Safe_Driving_Driver_Engagement_v1_2_ebce03a443.pdf)).

**What to do**

1. Finish the live check in [[Phone In Hand Plan]]. Keep the wrist rule as decided there.
2. Add one debounced `phone_in_hand` flag, off by default. Fusion decides what it does.
3. Try the 5 s / 60 % / 0.50 setting first. It loses one event of 54 and has about a quarter of the false
   starts. If a faster response is wanted, show a visual cue at about 2 s and keep the buzzer for 5 s.
4. Run the detector about 3 to 5 times a second, not on every frame, and lower that rate first when the
   Pi is hot (X2).
5. Keep "looking at a resting phone" as a separate gaze signal, as already decided on 21 December.

**Data.** The best public lead is [DAOS](https://arxiv.org/html/2601.11990): colour, infrared and depth,
44 people, four views, 2.58 million object boxes, and phone-holding actions (**source**). Its licence and
access are not stated on the page, so ask the authors first. It would supply missing negatives: consoles,
mounts, resting phones, wallets.

**Risk.** The numbers are from the development drivers and will drop on our camera. Resting phones remain
the weak point.

**Success.** At most 2 false starts/h and at least 80 % of events caught in a live check, with the face
model still at 15 fps or more.

### M3 Tell looking down from closed eyes

**Problem.** When a driver looks down, the upper lid covers the eye, and the eye-opening ratio (EAR) reads
it as closed. In the other direction, a real nod past 25° resets the closure count in the face model. The
gaze estimate also reports "away" when the driver looks ahead.

**Evidence**

- **Measured**: "looking away" was reported in 26 % of frames while the person looked ahead. Cutting the
  face from the full-resolution image raised the calibration separation from 0.054 to 0.183
  ([[Eye Calibration]], [[Demo Prep 2026-11-23]]). Both
  come from the 23 November session; I found no later measurement of the "away" share.
- **Measured**: the nod reset was fixed only in the simulator's webcam bridge (`ClosureHold` in
  `sim/src/rtdms_sim/webcam_pi.py`).
- **Source**: an eyelid angle computed from 3D landmarks varies less with viewpoint than EAR
  ([Wolter et al., Nov 2025](https://arxiv.org/abs/2511.19519), abstract read only; it gives no numbers).

**What to do**

1. Compute the eyelid angle from the landmarks the face model already produces and compare it with EAR on
   public closed-eye and looking-down images. No new network is needed.
2. Report *looking down* as its own state when the head or iris points down and the lid angle still looks
   open. Report null when the two disagree strongly.
3. When the iris estimate is poor, use head direction only for "away", with a longer limit.
4. Move the simulator's closure hold into the shared face code, with tests.

**Risk.** Treating a real slump as "looking down" would be dangerous. The rule must only ever lengthen the
time to a gentle alert; a closure that already counts as `drowsy` with a falling head must still alarm.

**Success.** "Away" below 5 % of frames when looking ahead; no lost closures in the existing tests; fewer
false drowsy events on looking-down clips.

### M4 Short-term microsleep risk, in shadow mode

**New idea, for later.** PERCLOS reacts slowly. A small model on blink length, blink speed and closure
could estimate the risk of a microsleep in the next few seconds.

- **Source**: [Makowski et al., 2023](https://proceedings.mlr.press/v226/makowski24a/makowski24a.pdf)
  studied 47 people, including a sleep-deprived session, and predicted a microsleep in the next 10 s with
  an AUC of about 0.95 (0.87 on the harder cases). It used a 2000 Hz eye tracker and a chin rest, not
  driving, so expect much less from our camera.
- **Checked**: the data folder is public at [osf.io/hmyc4](https://osf.io/hmyc4/) (several GB of numeric
  arrays). I saw no face video in the listing and did not download it.
- **Source**: a [PERCLOS review (Abe, 2023)](https://pmc.ncbi.nlm.nih.gov/articles/PMC10108649/) found that
  definitions vary and that sensitivity is low at moderate drowsiness; it favours combining measures.

**What to do.** Reduce the public eye signals to 15–30 fps, train a small tree model on blink features and
see what survives. Compare against PERCLOS and drive time. Log only; no alerts. This would feed the parked
"Fatigue Forecast v1 Plan" on branch `origin/docs/hr-forecast-2026-11-29`.

**Effort** medium. **Risk**: a frame rate of 15 fps may be too low for blink speed. **Success**: clearly
better than PERCLOS plus drive time on people the model has not seen; otherwise drop it.

### M5 Yawning as a supporting cue

**New, low priority.** Mouth opening is already available from the face landmarks. Yawns could support the
"getting tired" prompt but should never alert alone, because talking and singing look similar
(**judgement**). Commercial fleet cameras list yawning as one of several cues
([Samsara](https://www.worktruckonline.com/10230295/samsara-launches-drowsiness-detection-feature-for-fleets-worldwide),
search summary only). **Effort** small. **Success**: in shadow logs, yawns come before drowsy states more
often than chance.

## Simulation

### S1 Volunteer study in the simulator

**Problem.** The simulator proves that the code reacts. It does not yet show that the system helps a
driver. The thresholds for weaving and lane departures come from a scripted driver, and the volunteer
sessions in [[CARLA Driving Simulation Plan]] have not been run.

**Evidence**

- **Measured**: scripted weaving triggered the steering-reversal rule (24/min) but not the lane-position
  rule (ratio 1.6 against a limit of 2.5) ([[Sim Driving Metrics]]).
- **Source**: a crossover study of 24 sleep-deprived drivers found that lane-position variation rose by
  10 cm in a simulator but 2.8 cm on the road, and the two were not significantly correlated after sleep
  loss ([Koopmans et al., 2023](https://pmc.ncbi.nlm.nih.gov/articles/PMC9894419/)). Simulator limits must
  not be copied to a real car.

**What to do**

1. Each volunteer drives twice, with and without the assistance, in balanced order. Start with safe,
   scripted distraction tasks. Do not deprive anyone of sleep.
2. Ask for a sleepiness score (KSS) every 5 minutes and add scripted hazards (S2).
3. Report: alerts per hour, false alerts per hour, time to look back, lane departures, reaction time, and
   a short trust and annoyance questionnaire.
4. Save numbers only, no video.

**Needs a decision.** This involves people, consent and possibly the supervisor's or faculty's approval.
The present rule is not to record anyone, so even score-only logging needs the user's yes. The data must
not be used to train the phone model.

**Effort** large. **Risk**: with 5 to 10 people the results are descriptive, not statistical proof.
**Success**: a results table for the report with an interval on every number, and thresholds based on
people, not a script.

### S2 Hazards and earlier collision warnings

**New idea.** Add two or three repeatable events: a lead car braking, a car cutting in, a stopped car.
When the driver is distracted or drowsy, give the forward-collision warning earlier.

- **Source**: Euro NCAP v1.2 rewards collision warnings that come at least 200 ms earlier, and lane support
  that adapts, when the driver is distracted or impaired.
- **Measured**: the simulator already links the driver's state to speed limits and lane keeping. A
  forward-collision warning linked to that state was not found in the code.

**Effort** medium. **Risk**: more traffic code; the 60-car scenario already crashes CARLA. Use one or two
scripted cars. **Success**: minimum time-to-collision and collision count, system on against off, over
repeated runs. This is also the strongest live demo (**judgement**).

### S3 A timing scorecard from the scenarios

**Enhancement.** Turn the 12 headless scenarios into one pass/fail table against published times. This gives
the report a recognised yardstick.

| Behaviour | Source value | Ours today (from the code) |
|---|---|---|
| Single long look away | 3–4 s (Euro NCAP) | 2 s, stricter |
| Repeated short looks | 10 s away within 30 s (Euro NCAP) | None |
| Microsleep | 1–2 s closure (Euro NCAP) | `drowsy` at 1.5 s closure |
| Sleep | 3 s or more (Euro NCAP) | Same `drowsy` alert; no stronger step until 8 s |
| Unresponsive | Eyes closed 6 s or more, or no look back within 3 s of a warning (Euro NCAP) | 8 s closure |
| Looking down | Warn after 3.5 s at 50 km/h and above, 6 s from 20 km/h (EU rule) | 2 s at all speeds |
| Sensor not working | Tell the driver within 10 s (Euro NCAP) | Not covered |

The EU rule is
[Regulation 2023/2590](https://eur-lex.europa.eu/eli/reg_del/2023/2590/oj/eng). Call the result "compared
with", never "compliant": a real assessment is done on a vehicle by a test laboratory.

**Effort** small. **Success**: one command prints the table.

### S4 Fault scenarios

**Enhancement.** Add scripted faults: camera thread dies, link drops during an alert, phone disconnects
during an SOS, face lost during a closure, late data. The last real failure of this kind, a dead vision
thread with the service still "active", was found live (D50). **Effort** small. **Success**: each fault
ends in a visible notice or a safe state, never silence.

### S5 Smaller simulator fixes

- Keep-right can choose an exit lane; exclude lanes that leave the road.
- Find and fix the CARLA tick crash with 60 cars, or fix a documented limit at 40.
- Add engine and road sound, and a rest area as the target for the break reminder (E3 in the plan).
- Save a CARLA recording with the alert timeline as a backup for a live demo that fails.

## Phone app

Scope stays as in [[Mobile App End-User Scope]]: an English-only product for the driver.

### A1 Check-in before driving and rest-stop prompt

**New idea.** Two quick questions before the first drive of the day: hours slept, and hours awake. If the
answer is poor, suggest resting and bring the first break reminder forward from 2 h. When the driver is
tired, offer one large button that opens the nearest rest area or fuel station in the maps app.

- **Source**: compared with 7 hours or more, crash rates were 1.3 times higher after 6–7 h of sleep, 1.9
  after 5–6 h, 4.3 after 4–5 h, and 11.5 below 4 h
  ([AAA Foundation, 2016](https://aaafoundation.org/acute-sleep-deprivation-risk-motor-vehicle-crash-involvement/)).
  The study used self-reported sleep and excluded midnight to 6 am.
- **Measured**: drive time alone predicted later drowsiness better than heart rate (AUROC 0.825 against
  0.574 at 5 minutes), so simple context is worth using ([[Physiology Decision Log]] and the forecast
  branch).
- **Source**: Euro NCAP accepts a rest-area suggestion as a drowsiness warning.

**What to do.** Make the check-in skippable, keep answers on the phone, and change only reminder timing.
Never lower an alert because someone says they slept well. The maps link needs no map inside the app.

**Effort** small to medium. **Risk**: people skip it or answer carelessly. **Success**: answered on most
test drives in under 10 s.

### A2 "This alert was wrong" and a clear reason

**Planned earlier, not built.**

**Problem.** Fusion reasons are vague ("face drowsy"), and there is no way to mark a false alert. The
button is listed as adopted in the scope notes, but I found none in `app/src`.

**What to do.** After the drive, never during it, list each alert with a plain reason such as "Eyes closed
for 2.4 s" and the choices *Right*, *Wrong* and *Not sure*. Show the false-alert rate per type in
Diagnostics. Do not tune anything automatically.

**Effort** small in the app; exact durations need extra fields from the Pi. **Risk**: drowsy drivers
misjudge themselves, so this measures annoyance, not truth. **Success**: false alerts per hour by type for
every test drive.

### A3 Notice when this phone is picked up

**New idea.** The app already uses background motion sensors for crash detection. The same sensors, plus
screen state, can show that the driver's own phone was picked up while the car was moving. It would support
the camera at no cost to the Pi.

- **Source**: an insurance-industry study used phone motion as a stand-in for handling and found trends in
  line with roadside observation
  ([Reagan et al., 2024](https://www.iihs.org/research-areas/bibliography/ref/2290)). This is agreement in
  trends, not per-event accuracy.
- **Measured**: no screen or pick-up logic was found in `app/src` or the native module.

**What to do.** Log it in shadow mode first and compare with camera events. Later, fusion could shorten the
held-phone window when both agree. It must not alert alone: a passenger may hold the phone, and the driver
may hold a different one.

**Effort** medium. **Risk**: potholes, mounts, navigation use, battery. **Success**: catches most scripted
pick-ups in a parked and simulated test, with few triggers in a mount.

### A4 SOS test and a second route

**Problem.** The full path from a crash to a message on a real phone has not been seen end to end, and the
WhatsApp path uses an unofficial library that can be banned (accepted risk, [[WhatsApp SOS Relay]]). SMS
already runs in parallel, so there is one fallback.

**What to do**

1. Add "Send a test message" for each contact, clearly marked as a test, and show the last success date.
2. Before each drive, warn if the relay cannot be reached, SMS permission is missing, or no contact is set.
3. Consider the official WhatsApp API for the emergency template only. Its
   [pricing](https://developers.facebook.com/documentation/business-messaging/whatsapp/pricing) is per
   message, with Egypt rates under one US cent according to third-party trackers (search summary only). It
   needs a business account and an approved template, so it suits a product more than the demo.

**Effort** small for 1 and 2, medium for 3. **Success**: a complete drill on real phones, with the time to
arrival recorded.

### A5 Trip timeline and safer score

**Enhancement.** Show alerts, breaks and "getting tired" periods along one timeline, and the usual hour when
tiredness begins after several trips. In the score, count only alerts not marked wrong (A2). **Effort**
small to medium. **Risk**: too few trips to show a pattern, so hide it until there is enough data.

### A6 Prepare for Android's developer verification

**Source**: from 30 September 2026 Android requires verified developers for installs in four countries, with
wider rollout in 2027. Free limited-distribution accounts cover a small number of devices
([announcement](https://android-developers.googleblog.com/2026/03/android-developer-verification.html),
[details](https://developer.android.com/developer-verification)). Egypt is not in the first group, so the
demo is not blocked. Register before sharing the app more widely. **Effort** small; the account holder must
do it.

## Cross-system

### X1 Attention and drowsiness rules in fusion

**Problem and evidence** (all **measured** in the code)

- The face model emits `warning` (PERCLOS at 15 % or more, or long blinks), and the app can show "Getting
  tired", but `decide()` in `fusion/src/dms_fusion/__init__.py` handles only `drowsy` and `distracted`.
  Early tiredness therefore prompts nothing.
- Only a single continuous look away counts. Many short looks never add up.
- If the face disappears before the 8 s closure limit, nothing escalates. A test documents it:
  `sim/tests/test_fake_pi.py:51`.
- `distracted` is ignored, and its reason is lost, whenever another alert is active.

**Outside support** (**source**)

- Euro NCAP v1.2 counts 10 s of looking away within 30 s, treats a driver as unresponsive after 6 s of
  closure or no look back within 3 s of a warning, and wants sleep warnings to be distinct from
  distraction warnings.
- A 2026 US study reports that staged drowsiness alerts can improve lane keeping, at least in the short term
  ([Brown et al., DOT HS 813 564b](https://rosap.ntl.bts.gov/view/dot/93224), abstract read only).

**What to do**

1. `warning` gives one calm message on the phone, with no buzzer, at most every few minutes.
2. **Built 22 Dec (D58), not run on the Pi.** Eyes closed long enough to be `drowsy` (1.5 s), then face lost: keep counting for a limited time and raise the alarm. A face lost
   with the eyes open stays "not visible".
3. Add the 10 s in 30 s rule in **shadow mode only** at first. With 26 % false "away" frames, a driver
   looking ahead would build up about 7.8 s in every 30 s, almost the limit. Measure that share again first; M3 may be
   needed before this rule can alert.
4. Test 6 s against 8 s for "unresponsive" on recorded and simulated traces. The 8 s value is an earlier
   user decision, so bring back results, not a silent change.
5. Keep every reason in the decision, even when a stronger alert is active.

**Effort** small. **CPU** negligible. **Risk**: more prompts, so more annoyance; hence shadow mode and rate
limits. **Success**: the documented gap test is replaced by one that expects the alarm; existing fusion, Pi
and simulator tests pass; shadow logs show the added prompts per hour.

### X2 Pi reliability and a measured budget

> [!success] Software part built 22 Dec, not yet run on the Pi
> Lower load, load shedding when hot, in-place recovery, health log. Details: [[Pi Runtime]].

**Evidence** (**measured**)

- 82.6 °C and 12–14 fps while the video was being watched, against about 22 fps otherwise. The Pi
  rebooted by itself five times on 23 November, at least two of them from being moved, and restarted again
  on 22 December ([[Demo Prep 2026-11-23]], [[Phone In Hand Session Report 2026-12-22]]).
  During that last demo it got hot and stopped answering; it is resting now.
- The combined load of all models has never been formally measured.
- If the vision thread ends, `StreamPipelineSource.run()` reports one bad frame and the service stays
  "active". The unit restarts only when the process exits, and there is no watchdog.

**Source**: Raspberry Pi states that throttling starts at 80 °C. In its tests an uncooled board stayed just
above 85 °C under load, and one with the Active Cooler settled near 60 °C
([Raspberry Pi, 2023](https://www.raspberrypi.com/news/heating-and-cooling-raspberry-pi-5/)).

**What to do**

1. Check the cooler, the 27 W supply and the cable first. This is the cheapest likely fix (**judgement**);
   the notes point to
   power or a loose cable for the reboots, and heat may be a separate problem.
2. Log temperature, throttle and under-voltage flags, fps and memory to disk, so the next reboot leaves
   evidence.
3. Exit the process when vision dies, and add a systemd watchdog tied to fresh frames, not to the process
   being alive.
4. Run a 30-minute test with everything on. When hot, reduce the phone detector first, then pose, and never
   the face model below 15 fps.
5. Decide on the AI HAT+ only after that ([[Pi Setup Plan]]).

**Effort** medium; steps 2 and 3 can be written without the Pi. **Success**: 30 minutes under 80 °C with no
throttling, face at 15 fps or more, and automatic recovery within 10 s of a killed vision thread.

### X3 Send the phone's speed to the Pi

> [!success] Built 22 Dec, off by default, not yet run on the Pi or in a car
> Points 1, 2 and 4. Point 3 waits for the fusion rules (X1). Details: [[Pi Runtime]].

**Problem.** There is no speed field in `contracts/pi-link/CONTRACT.md`. The phone knows its GPS speed, but
the Pi treats a parked car and a motorway the same (**measured**).

**Source**: the EU rule applies above 20 km/h and allows 6 s of looking down at lower speed and 3.5 s from
50 km/h. Euro NCAP expects warnings from 20 km/h.

**What to do**

1. Add speed, accuracy and age to the phone-to-Pi messages through a contract change request.
2. Below about 10 km/h for several seconds, silence distraction and phone buzzers. **Never** silence closed
   eyes or an active emergency.
3. Allow a longer look away at low speed.
4. If the speed is missing, old or inaccurate, behave exactly as today.

**Effort** medium (contract, app, Pi, fusion, simulator). **Risk**: GPS fails in tunnels and lags when
moving off; rule 4 covers this. **Success**: no distraction alerts when parked, unchanged alerts at speed,
and a test for lost GPS while moving.

### X4 Tell the driver when monitoring is not working

> [!success] Built 22 Dec, not yet run on the Pi or a phone
> The unit now tells the phone apart: no pictures, lens covered, no face, eyes cannot be judged
> ([[Project Log 2026-11]] D60). The app shows one calm notice after about 8 to 10 s and says it once
> while moving (`app/src/pi/notice.ts` in the redesign branch, uncommitted). Dark glasses are not
> detected.

**Problem.** The app shows "Face not visible", but there is no separate notice for a covered camera, an
unusable image or a lost calibration, and the contract has no field for them (**measured**). Silence looks
like safety.

**Source**: Euro NCAP asks for a notice within 10 s when the system cannot work, and the EU rule asks for a
failure warning when the sensor is obscured.

**What to do.** Use image brightness and sharpness, time without a face, and calibration drift to give a
short reason: camera blocked, face not visible, please set up again. One calm notice on the phone, no
buzzer. State plainly when the eyes cannot be judged, for example behind dark glasses.

**Effort** small to medium. **Risk**: nagging in normal gaps, so require about 10 s. **Success**: covering
the camera gives a notice within 10 s, and an ordinary drive gives none.

### X5 Finish the unfinished paths

- **Incident clip.** Frames are saved with `jpeg=None` (`pi/src/rtdms_pi/main.py:123`), so an incident has
  data but no picture. Finish it only as short, local, opt-in clips with automatic deletion. Privacy needs a
  user decision.
- **Bluetooth pairing.** The link still runs in open development mode ([[Phone-Pi Link]]). Turn on pairing
  before any use outside the lab.
- **Stored settings.** `sensitivity`, `eye_closure_s` and `offroad_gaze_s` are saved on the Pi but not
  applied. Remove them from Diagnostics. Euro NCAP does not allow manual sensitivity, so applying them is
  the worse choice. 22 Dec: the user chose to remove `sensitivity` (D59); the sliders in seconds are undecided.
- **Buzzer.** It has never sounded on the Pi. It is a short check once the Pi is available.

## Suggested order

1. **Now, laptop only**: X1, M1, S3, S4, and the code for X2 steps 2 and 3.
2. **When the Pi is back**: cooling and power check, soak test, buzzer, confirm M1, live check for M2.
3. **Then**: X3, X4, A1, A2, M3.
4. **For the report**: S2, then S1 once consent and approval are settled.
5. **If time remains**: A3, A5, M4, M5.

## Considered and not recommended

| Idea | Why not |
|---|---|
| Heart rate or HRV as a fatigue detector | Already tested: no gain beyond drive time ([[Physiology Decision Log]]). Keep it for vital signs only |
| Another whole-image texting classifier | Tried several times; false alarms stayed high and transfer to another cabin was weak ([[Texting Mirror Evaluation]]) |
| DMD infrared data | The [dataset page](https://dmd.vicomtech.org/) now offers colour only |
| One network for every task | Large retraining effort, and one regression would affect every alert |
| Eating detection | F1 0.634 at 9.43 false alarms/h in the fair evaluation, and lower risk than phone use |
| Buying the AI HAT+ now | Measure the combined load first; cooling may be enough |
| A language or vision-language model on the Pi | Too slow beside the current models, and it adds unclear failure modes |
| Recognising who the driver is | Biometric identification; the EU rule excludes it and it conflicts with the privacy promise |
| Cloud video or a fleet dashboard | Breaks the local-only rule and is outside the driver product |
| Sensitivity sliders | See X5 |
| Moving the simulator to CARLA UE5 | Tried and rejected: too slow on this laptop |
| Training the cabin model on CARLA images | CARLA shows the road, not a realistic infrared driver |
| Automatic calls to the emergency number | A false crash would call a public service. Keep contacts first |
| Arabic interface | The user chose English only |

## Limits of this research

- No tests or models were run. Project numbers come from existing notes, result files and code.
- Uncommitted work by others was read as it stood on 22 December 2026 and may change.
- "Not found" in the code means a text search found nothing. It is strong evidence, not proof.
- For three linked studies (eyelid angle, staged alerts, telematics) only the abstract or summary page was
  read.
- Euro NCAP and the EU rule describe new cars. They are used here as design targets only.
