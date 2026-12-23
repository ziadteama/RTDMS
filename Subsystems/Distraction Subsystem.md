---
title: "Distraction Subsystem (IR Camera: Phone / Drink / Food)"
tags:
  - subsystem
  - implementation
  - vision
  - phone
  - distraction
aliases:
  - rtdms-distraction
  - distraction detection
  - IR distraction
status: v2-live-on-pi
code_path: models/distraction
language: Python 3.11+
owner: TBD
---

# Distraction Subsystem (IR Camera: Phone / Drink / Food)

↑ [[Home]] | Model index: [[Models Index]] | Target: [[Raspberry Pi 5 Target]]

Driver distraction from the **infrared cabin camera at the centre mirror** (Pi 5 + 160° NoIR
camera); also runs on a PC with a video file or webcam. One small detector (**YOLO26n**, trained
on gray / IR images) finds phone, drink and food boxes; the face mesh (shared with
[[Face Subsystem]]) gives the lower-face zone and head pose; YOLO26n-pose gives the wrists. Rules
in seconds and face-width units turn these into ALERT / WARNING events (JSONL log).

**Code:** `models/distraction/` (in main). Release detector shipped 2026-10-19; **v2 (action
classifier + phone checks) is what the Pi stream runs** — see [v2](#v2-what-the-pi-runs) below.

**Supersedes [[Phone Subsystem]] for the IR camera.** `models/phone/` (State Farm classifier) is
kept, not deleted.

Docs: [`README.md`](../models/distraction/README.md) ·
Model card: [`models/README.md`](../models/distraction/models/README.md) ·
Rebuild: [`docs/REPRODUCE.md`](../models/distraction/docs/REPRODUCE.md) ·
Experiments: [`docs/OVERNIGHT_REPORT.md`](../models/distraction/docs/OVERNIGHT_REPORT.md)

## v2: what the Pi runs

Instead of finding the phone as a box, v2 classifies what the driver is doing from a crop around
the face (face mesh), then confirms a phone where it should be. Run with
`scripts/stream.py --hybrid --no-detect` (MJPEG stream with face mesh overlay and drowsiness /
PERCLOS on the same page). Code: `scripts/hybrid.py`, `scripts/hybrid_alerts.py`; research and
reports: `models/distraction/action_v1/` (`REPORT_v2.md`, `DECISIONS.md`).

| Model (`models/action_v2/`, INT8 NCNN, 1.6 MB each) | Input | Output |
|---|---|---|
| `action_n224` (YOLO26n-cls) | upper-body crop, 2.5 × face size, 224 px | normal, call, texting, drinking, eating, hand_on_face, other |
| `phone_ear_n128` | crop just outside each ear, 128 px | phone_in_hand / empty_hand |
| `phone_lap_n128` | square under the chin, 2.5 × face size, 128 px | phone_in_hand / empty_hand |

| Alert | Rule |
|---|---|
| Call | action = call in ≥ 70 % of the last 2 s **and** mean ear phone probability > 0.5 |
| Texting | action = texting in ≥ 70 % of 1.5 s **and** mean lap phone probability > 0.4 |
| Hand on face, other | never alert |

Results against the release detector (same clips): SynDD test calls 37/39 vs 34/39, texting
18/41 vs 14/41, 0 false alarms per hour for both; 3MDAD calls 30/30 vs 24/30, texting 24/30 vs
17/30, false alarms 19.6 vs 14.2 per hour; DAD real IR calls 5/5 vs 4/5, false alarms **3.6 vs
79.2 per hour**. The Pi stream runs without the box detector (`--no-detect`). Drinking
there comes from the hand-at-mouth check below.

### Held phone (`--held-phone`, 22 Dec 2026)

> [!warning] Off by default, on in the Pi's settings since 22 Dec
> Unreliable on our camera so far, see the live review below. The numbers come from the 10 SynDD development drivers that also chose the timing, so expect worse on our camera.

`src/rtdms_distraction/held_phone.py` runs the phone box detector (`det_v2d`) 2.5 times a second beside the
other checks, so `--no-detect` stays on. It alerts when a phone scores at least 0.40 in 60 % of the last
3 s, and stops at 30 % (0.50 over 5 s until 23 Dec; the table is for that older rule). During a call alert it rests. A lost face: see below.

| Detector runs every | Held-phone events caught | False starts in 47 min | Median delay |
|---|---|---|---|
| 0.2 s | 43 of 54 | 1 | 2.8 s |
| **0.4 s (normal)** | 42 of 54 | 2 | 2.8 s |
| 0.6 s (warm) | 42 of 54 | 1 | 3.0 s |
| 1.0 s (hot) | 42 of 54 | 1 | 3.2 s |

- **Why 0.4 s:** half the work of 0.2 s for one event fewer. One false start more or less is too few to rank the rows.
- **Wrist rule:** a phone more than 1.5 box lengths from both visible wrists does not count. A hidden wrist never rejects it. It dropped 1.4 % of the detections and changed no event. SynDD has no phone lying on a seat or mount, so its benefit is unproven.
- **Idle rate:** while no phone is in sight the detector runs every 0.8 s, and the checks it skips count as "no phone". Same replay: 42 of 54, 2 false starts, median delay 3.2 s, 45 % fewer runs.
- **Cost:** 61 ms per run was measured on the Pi earlier, alone, with the square input. It no longer holds up the camera loop, see [[Pi Runtime#All models together (22 Dec)]]. The 15 fps floor still has to be checked on the Pi.
- **Known limit:** for the first seconds after start-up or a lost face the window is only half full, so about 1.5 s of phone is enough.

**Face lost (22 Dec, after the first Pi run).** Looking down at a phone hides the face, and no face used to switch this
check off. It now goes on for 10 s after the last face while the pose sees a body, and the Pi passes the alert on without a
face. Replay of 20 development videos, 54 held phones: with half of the face time removed the old rule found 28, the new one
41, no more false alerts; on the videos as recorded 42 and 41. The live view draws the phone with its score. The TEXTING row
is gone from that page: its model was removed earlier, so it could only say "none". This check covers texting.

**Live review (23 Dec): the phone must be inside the picture.** A phone held low for about 14 s never alerted. The scores
were like those of 22 Dec (median 0.53 against 0.55), but the phone was seen only in short bursts. The camera pointed too
high, so the phone touched the bottom edge. Moving the best saved picture down by 20 of 480 pixels took its score from 0.46
to 0.05; the face sat about 25 pixels lower than in the two pictures left from 22 Dec. The wrist rule rejected no phone in
the 23 saved pictures. **Mount the camera so that the
face is in the upper half and both hands and the lap are visible.** The model itself is weak on our camera: even a phone in
full view scores 0.4-0.7.

**Faster rule (23 Dec).** The demo of 21-22 Dec felt far better to the user. It ran the same detector with 0.40 over 1 s,
at nearly every second frame and without the wrist rule, and drew a red box on every phone. Both model shapes score the
saved pictures alike, so the alert rule was the difference. Same development videos, 0.4 s between checks, 0.8 s when idle:

| Rule | Texting found | False starts in 47 min | Median delay |
|---|---|---|---|
| Demo: 0.40, 1 s, every look | 13 of 17 | 10 | 0.6 s |
| Before: 0.50, 5 s | 15 of 17 | 0 | 3.0 s |
| 0.40, 2 s | 15 of 17 | 2 (5 on a hot Pi) | 1.4 s |
| **Now: 0.40, 3 s** | 15 of 17 | 0 (1 when warm or with the face hidden half the time) | 1.9 s |

The red box is back and shows before the alert. The rule was chosen on these same videos, so expect more false starts live.
It would not have saved the 14 s of 23 Dec: there the phone mostly scored under 0.40, at the edge of the picture.

### Drinking check (`--held`, 22 Dec 2026)

> [!warning] First Pi run (22 Dec): false alerts with an empty hand on the ear and while eating
> The cup model scored an empty hand 0.71-0.92 while the action classifier gave drinking only 0.02-0.04. Fixed on the
> laptop the same day, not on the Pi yet: the action classifier must also have scored drinking 0.4 or more in the last
> 1.6 s. On 192 moments of 6 SynDD drivers that classifier never saw: real drinks 12 / 12 before and after, false
> alerts 4 before and 1 after of 180. Any limit from 0.2 to 0.5 did the same. SynDD shows no empty-hand-on-ear false
> alert to begin with. Live on the Pi on 23 Dec an empty hand on the ear gave no alert; the black flask is still unchecked.
>
> **Tilted bottle (23 Dec):** seen from the side it scored only 0.05-0.5 with the cup model while the action classifier gave
> 0.6-1.0, so about 7 s of drinking alerted for 0.6 s. Drinking now also alerts without a cup when that classifier stays at 0.7
> or more for 2 s with the hand at the mouth and no phone at the ear. Replay of the logged scores: 5.1 s. Same 192 moments:
> drinks 12 / 12, false alerts 1 / 180, eating 11 / 12, all unchanged. One live bottle is all the evidence so far; this part is not on the Pi yet.

`models/distraction/scripts/held_live.py` finds a hand at the mouth, then asks a small cup model whether
it holds a cup or bottle. On 22 Dec the model changed from `held_food3` to **IR-4** (`held_cup_ir4.onnx`,
threshold 0.7), it now looks at two crops of the hand, and **only cups and bottles count**. Before, "food"
counted too, and that caused most of the false alarms.

Compared on 10 SynDD validation drivers (20 drinking clips, 20 eating clips, 1.09 h in all), pose about
every 0.15 s as on the Pi, same 3-of-5 rule. The old and new settings were compared on the clips used to choose them, so expect
somewhat worse results on new drivers.

| Setting | Drinking caught | Eating caught | False alarms/h |
|---|---|---|---|
| Before: `held_food3`, cup + food ≥ 0.5, wide crop | 17 / 20 | 7 / 20 | 81.7 |
| `held_food3`, cup only ≥ 0.5, wide crop | 15 / 20 | 1 / 20 | 11.0 |
| `held_food3`, cup only ≥ 0.5, both crops | 20 / 20 | 2 / 20 | 14.7 |
| IR-4 ≥ 0.7, wide crop | 12 / 20 | 0 / 20 | 3.7 |
| **Now: IR-4 ≥ 0.7, both crops** | **19 / 20** | 0 / 20 | **4.6** |

- **This check no longer detects eating** (see the bite model below). The old check caught 7 of 20 at 82 false alarms per hour, which
  is not usable. The fusion flag is still called `eating_drinking`.
- **All 5 remaining false alarms came from one driver.** With so few clips, treat 4.6 as a rough figure.
- **Both crops stay** because on the product camera the bottle fell outside the training crop (23 Nov).
- **When the Pi is hot** the hand is checked less often ([[Pi Runtime]]), so 2 hits are enough instead of 3:
  19 / 20 at 5.5 false alarms/h when warm, 15 / 20 at 3.7 when hot.
- **Cost:** one extra small classifier run, and only while a hand is at the mouth.

## Eating: bite model, information only (22 Dec 2026)

> [!warning] Never an alert. On in the Pi's settings since 22 Dec, but its hit rate on the project's camera is not measured

`scripts/stream.py --held --eating` adds an `eating` entry to `/status`: `on` for 20 s after a bite, `meal`
after two bites within 60 s. Each time a hand is at the mouth, a small model judges the last 4 s of hand and
face movement plus 16 small pictures. A phone or a drink cancels the bites of the last 5 s, not the earlier ones.

| Test (drivers kept sealed until the model was frozen) | Caught | False alarms/h | F1 |
|---|---|---|---|
| SynDD, 14 drivers, 3.6 h | 25 / 28 (89 %) | 1.7 | 0.85 |
| Drive&Act infrared, 3 drivers, 2.0 h | 15 / 18 (83 %) | 4.0 | 0.73 |

- **Why it works now:** a SynDD eating clip is usually one bite, then chewing with both hands on the wheel.
  Earlier models learned the whole clip. This one judges only the bite.
- **It can only see bites.** Chewing alone, or a hand hidden from the camera, is missed.
- **It runs on its own thread**, so the camera loop does not wait. The Pi cost is still to be measured.
- Model card: `models/distraction/models/README.md`. How it was made: [[Eating Model Plan 2026-12]] and
  [[Eating Model Log]].

## Release detector: what it detects (default `simple` mode)

| Behaviour | Rule |
|---|---|
| `phone` | phone box in ≥ 60 % of the last second → **ALERT** |
| `phone_in_hand` | head ≥ 15° down from the driver's baseline + a wrist low and central → **WARNING** after 2 s, **ALERT** after 3 s |
| `drinking` | drink box over the lower face for 0.5 s → **ALERT** |
| `eating` | food box over the lower face → ALERT (**not reliable**: food is rarely visible) |

## Shipped models (in git)

| File | Use |
|---|---|
| `det_v2d_ir_512_ncnn_model/` | **Default** detector, FP32 NCNN, 512 px (PC and Pi) |
| `det_v2d_ir_512_det_aciq_mixed_ncnn_model/` | Same model, INT8 mixed (2.8 MB, ~20 % faster on Pi, same accuracy within noise) |
| `det_v2d_ir_512.onnx` / `det_v2d_ir_512.pt` | ONNX (Hailo DFC input) / PyTorch weights |
| `det_v2h_fish_512_ncnn_model/` | Fisheye-tuned alternative for the real Pi camera (phone 0.35, drink 0.55) |
| `yolo26n_pose_320_ncnn_model/` | Wrist keypoints for the texting rule |

Thresholds (tuned on 10 validation drivers): phone 0.40, drink 0.45, food 0.40.

## Key results (alert level, 10 FPS)

| Test | Phone right ear | Phone left ear | Texting | Drinking | Phone false alarms |
|---|---|---|---|---|---|
| SynDD test, 10 unseen drivers | 80 % | 100 % | 41.5 % (46 % with warnings) | 90 % | 0 / h |
| 5-fold by driver, 59 drivers (mean) | 89 % | 97 % | 65 % | 66 % | 9.0 / h |
| 3MDAD, 50 unseen drivers | 80 % | 92 % | 96 % right hand / 16 % left | 68–80 % | 8 % of normal clips |
| DAD, 3 unseen drivers, real IR | 4 / 5 calls | | 5 / 6 | 2 / 2 | **69 / h** |

Eating with these box rules: 0 % everywhere (see the bite model above). False alarms depend strongly on camera position.
Speed (laptop CPU, NCNN, 4 threads): FP32 28.3 ms, INT8 22.6 ms per frame.

## Status

| Item | State |
|---|---|
| Detector + rules + tests | **Done** |
| Release models in git (FP32 / INT8 / ONNX / pose) | **Done** (2026-10-19) |
| v2 action classifier + phone checks, live on the Pi with face mesh | **Done** (2026-11) |
| Pi 5 bench with every model running (incl. drinking detector) | Open |
| In-car volunteer recording | Open (`docs/IN_CAR_TEST_PROTOCOL.md`) |
| Eating (bite model) | Information only, off by default; Pi and own-camera test open |

## Camera failure behaviour (2026-11-22)

`scripts/stream.py` exits with status 1 when the camera cannot be opened (no camera found, or no
frames within 5 s) or the pipeline thread crashes (`pipeline_worker`; `--video` replay unchanged).
The unit `pi/rtdms-camera.service` uses `Restart=on-failure`, `RestartSec=30`,
`StartLimitIntervalSec=600`, `StartLimitBurst=5`: a server that crashes later still restarts, but a
detached ribbon fails once per 30 s and stops after 5 tries instead of a 3 s crash loop. Recover with
`systemctl --user reset-failed rtdms-camera && systemctl --user start rtdms-camera`.
Test: `models/distraction/tests/test_stream_exit.py`.

> [!warning] Inside the Pi runtime this exit does not happen (2026-12-02)
> The runtime (`rtdms-pi-user`) runs `stream.pipeline_loop` in its own `vision` thread
> (`pi/src/rtdms_pi/sources.py`). On 2 Dec that thread died: `hybrid.py` passed an **empty eye
> crop** (face at the frame edge) to `cv2.resize`. The service stayed `active`, `/status` froze,
> `/stream.mjpg` closed at once and `/health` said `camera: lost` until a manual restart.
> - `hybrid.py` now skips an empty eye crop (phone-at-ear score unknown) and treats an empty
>   upper-body crop as no face. Applied on the Pi, with a backup, and in git.
> - Still open: a dead `vision` thread should end the runtime so systemd restarts it.
> - Full story: [[CARLA Simulator Build Record]] §16.5.

## Ownership

Branch zone `phone/<topic>`. See `models/README.md` and `.cursor/rules/git-branching.mdc`.
