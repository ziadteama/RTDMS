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

> [!warning] Off by default, not run on the Pi yet
> Built and tested on the laptop only, uncommitted. The numbers come from the 10 SynDD development drivers that also chose the timing, so expect worse on our camera.

`src/rtdms_distraction/held_phone.py` runs the phone box detector (`det_v2d`) 2.5 times a second beside the
other checks, so `--no-detect` stays on. It alerts when a phone scores at least 0.50 in 60 % of the last
5 s, and stops at 30 %. During a call alert it rests. A lost face gives false.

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
- **Known limit:** for the first seconds after start-up or a lost face the window is only half full, so about 2.5 s of phone is enough.

### Drinking check (`--held`, 22 Dec 2026)

> [!warning] Not run on the Pi yet
> Changed and tested on the laptop only, uncommitted. Try the plastic bottle and the black flask on the Pi before relying on it.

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

> [!warning] Off by default, never an alert, not yet run on the Pi or on the project's camera

`scripts/stream.py --held --eating` adds an `eating` entry to `/status`: `on` for 20 s after a bite, `meal`
after two bites within 60 s. Each time a hand is at the mouth, a small model judges the last 4 s of hand and
face movement plus 16 small pictures. A phone or drinking alert switches it off.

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
