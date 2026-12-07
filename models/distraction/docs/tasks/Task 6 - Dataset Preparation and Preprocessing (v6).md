# Task 6: Dataset Preparation and Preprocessing

**Project:** Real-Time Driver Monitoring System (RTDMS)
**Scope:** face monitoring, phone / drink / food (distraction) detection, and heart rate / HRV
**Prepared by:** Youssef Medhat (face and distraction models), Ziad Teama (heart rate / HRV)
**Date:** December 2026
**Programme:** B.Sc. Graduation Project, Computer Engineering, AASTMT

> This version answers the review comments. Every model now has the same specification fields
> (type, input, size, speed) and the same metrics (accuracy, precision, recall, F1, false alarms),
> and every choice states why it was made.

## Summary

Table: The three models at a glance

| Model | What runs on the Pi now | Accuracy | Precision | Recall | F1 | Status |
|---|---|---|---|---|---|---|
| **1. Face** (drowsiness, looking away) | MediaPipe face mesh + EAR / PERCLOS rules | 94.6 % | 0.947 | 0.942 | **0.945** | On the Pi |
| **2. Phone** (calls, texting) | Action classifier + ear / lap phone checks | ≥ 89.4 % | 0.831 | 0.781 | **0.805** | On the Pi |
| **2. Drinking** | Hand-at-mouth cup classifier (scores: IR-4; the Pi runs `held_food3`) | ≥ 98.4 % | 0.857 | 0.900 | **0.878** | On the Pi, display only |
| **2. Eating** | Temporal model on hand-at-mouth crops | ≥ 94.6 % | 0.591 | 0.684 | 0.634 | Experimental, off |
| **3. Heart rate** | Garmin watch heart rate, quality-gated; fatigue score logged only | 88.9 % | 0.171 | 0.176 | 0.173 | On the Pi; **not a fatigue detector** |

- Face: CEW test photos. Phone: SynDD + 3MDAD + DAD test clips. Drinking and eating: infrared
  test clips. Heart rate: fatigue score on the MPD-DF driving data. Section "How the models are compared" explains each number.
- Heart rate measures the pulse accurately (0.51 bpm error), but fatigue cannot be detected from
  it: on 47 drivers its fatigue score reaches F1 0.173, below a model that only knows the time
  spent driving (F1 0.277). Part 3 explains this.

Targets: vision F1 ≥ 0.85 with at most 5 false alarms per hour; heart-rate error at most 3 bpm.

## How the models are compared

Every model is described with the same **specifications** and scored with the same **metrics**,
on a fixed test set per part. Test drivers or people are never used for training, and every
threshold is chosen on validation data only.

**Specifications** (one row per model in each part):
- **Type:** network or rule, and number of output classes.
- **Input:** what the model looks at, and its size in pixels or samples.
- **Size:** model file size.
- **Speed:** time per frame, on the PC or on the Raspberry Pi 5 (marked).

**Metrics:**
- **Accuracy:** share of all decisions that are right.
- **Precision:** of all alerts, how many were right.
- **Recall:** of all real events, how many were caught.
- **F1:** one number that balances precision and recall (2·P·R / (P + R)). This is the main
  comparison number.
- **False alarms:** alerts when nothing was happening. Images are counted as a share of the
  negative images. Video is counted as **false alarms per hour** of test video.

**Why false alarms per hour can look big.** A driver feels false alarms by time, not by
percentage, so they are counted per hour of driving. A model that fires wrongly once every
minute scores 60 per hour, even if 99 % of its frames are right. For example, the release box
detector reached 69 false phone alarms per hour on the DAD infrared camera, because it read the
steering wheel in the hand as a phone. The target is at most 5 per hour.

**Why accuracy alone is misleading.** Most test time is normal driving. A model that never
alerts is already "accurate": 72 % on the phone test, 93.7 % on the drinking test, 93.4 % on the
heart-rate test. So the tables also show this "never alert" baseline, and decisions use F1 and
false alarms per hour.

**Two levels for video models.**
- **Per image:** is one frame or crop classified right?
- **Per alert:** over a whole clip, did the system raise the right alert? This is how the Pi works.
  Accuracy here is counted per clip and given as "≥", because a clip with two false alerts
  counts twice in the false-alarm list.

**Where numbers come from.**
- Most numbers are measured.
- Some precision, recall and F1 values are calculated from measured counts (for example, the
  face precision and recall from the CEW accuracy, false-alarm rate and class counts; they
  reproduce the reported F1 exactly).
- Models whose files no longer exist could not be re-tested on the common test set. They are
  listed in "Dropped and why" with the numbers they had.

## Part 1: Face model

### 1.1 Choices, in order

1. **One MediaPipe face mesh + simple rules** (EAR, blinks, PERCLOS, head pose, gaze).
   - *Why:* the model is pre-trained, so no face training data is needed. It is small (0.6 M
     parameters), so it runs on the CPU and leaves the AI HAT free.
   - *Result:* on the Pi it uses 73 % of one core (21 % of the whole Pi), so the face model does
     not need the AI HAT.
2. **Alert after 1.5 s of closed eyes**, not the planned 2–3 s.
   - *Why:* normal blinks last 100–400 ms; sleep-deprived blinks about 586 ms; microsleeps start
     above 500 ms. 2–3 s is too late to warn.
   - *Check:* normal blinking gives PERCLOS 6.25 % over 60 s, well under the 15 % alarm level.
3. **Head-pose gate:** eye closure is ignored when the head turns more than 30°.
   - *Why:* turning the head distorts EAR; looking at the gear stick would otherwise read as
     closed eyes.
4. **Gaze only as "on road / off road"**, not as gaze zones.
   - *Why:* geometry reaches 68.76 % on 7 gaze zones, vs 95.18 % for a CNN. Good enough for a
     yes / no "looking away" check, not for zones.
5. **Compared with two other eye-state models on CEW** (1,696 test photos). MediaPipe + EAR has
   the highest F1 (0.945) and is the fastest. Kept (table 4).
6. **Robustness check** on damaged CEW images. F1 stays above 0.85 in every case: gray (IR-like)
   0.945, dark 0.916, blur 0.900, low resolution 0.896, noise 0.895, heavy JPEG 0.877.
7. **On the Pi: LiteRT runtime** instead of the full MediaPipe package.
   - *Why:* MediaPipe does not install on the Pi's Python 3.13. LiteRT runs the same model files.
   - *Result:* 30 fps (the camera's limit), 13.5 ms per frame, 133 MB of memory.

### 1.2 Dropped and why

The table lists each option that was tried and dropped, with its specifications and the result
that decided it.

Table: Face: dropped options, specifications and results

| Option | Type / input | Speed | Result | Why it was dropped |
|---|---|---|---|---|
| Haar cascades (eye state) | OpenCV cascade on the gray image | 9.5 ms | F1 0.817; 26.1 % false alarms | Five times more false alarms than MediaPipe (5.1 %) |
| YuNet face detector + eye-state CNN (trained on MRL Eye) | Two networks; 32 × 32 eye crops | 11.8 ms | F1 0.933 | Less accurate and more than twice as slow (5.1 ms) |
| 2–3 s eye-closure alert (Project 1 plan) | Rule | — | Microsleeps start above 0.5 s | Too late; set to 1.5 s |
| Gaze zones | Geometry on face points | — | 68.76 % on 7 zones (CNN 95.18 %) | Not accurate enough for zones |
| Full MediaPipe package on the Pi | Same model, different runtime | — | Does not install on Python 3.13 | Replaced by LiteRT (same model, 13.5 ms) |

### 1.3 Data

Table: Face: datasets

| Dataset | Modality | Size | Classes | Used for |
|---|---|---|---|---|
| CEW | RGB face photos, 100 × 100 | 2,423 (1,192 closed, 1,231 open) | eyes open / closed | Tuning thresholds (727 photos) and testing (1,696: 834 closed, 862 open) |
| MRL Eye | IR eye crops | 84,898 images, 37 people | eyes open / closed | Training the comparison CNN: 58,636 (24 people) / 13,490 (5) / 12,772 (8) |

- **Why these datasets:** CEW has many labelled faces with eyes open or closed, which is exactly
  what EAR must separate. MRL Eye is infrared, like our night camera, so it trains the
  comparison CNN on the right kind of image.
- **Splits:** by person; thresholds are chosen on the tuning set only.
- **Preprocessing:**
  - Live: 640 × 480 at 30 fps; at night, gray copied to 3 channels plus CLAHE contrast.
  - EAR is median-filtered and scaled to each driver's own open / closed calibration.
  - CEW: faces padded and resized to 400 × 400. MRL: 32 × 32 gray, per-image normalisation,
    9 augmentation types.
- CEW and MRL Eye results come from the earlier Task 6 and Task 7 reports; the original files
  were lost in a PC reset.

### 1.4 Results

All three models were scored on the same 1,696 CEW test photos. "Closed eyes" is the positive
class; a false alarm is an open-eye photo called closed.

Table: Face: specifications

| Model | Type | Input | Size | Speed |
|---|---|---|---|---|
| **MediaPipe face mesh + EAR** | Face detector + 478-point mesh (0.6 M parameters) + rules | Face crop, 256 px | 3.6 MB | 5.1 ms (PC); 13.5 ms (Pi) |
| YuNet + eye-state CNN | Face detector + CNN, 2 classes | Eye crop, 32 × 32 | — | 11.8 ms (PC) |
| Haar cascades | OpenCV cascade classifier | Gray image | — | 9.5 ms (PC) |

Table: Face: results on the CEW test set (1,696 photos)

| Model | Accuracy | Precision | Recall | F1 | False alarms | Decision |
|---|---|---|---|---|---|---|
| **MediaPipe + EAR** | 94.6 % | 0.947 | 0.942 | **0.945** | 5.1 % | **Used** |
| YuNet + CNN (MRL Eye) | 93.5 % | 0.940 | 0.927 | 0.933 | 5.7 % | Dropped |
| Haar cascades | 80.7 % | 0.765 | 0.878 | 0.817 | 26.1 % | Dropped |
| Never "closed" (baseline) | 50.8 % | — | 0 | 0 | 0 % | — |

Precision and recall are calculated from the accuracy, false-alarm rate and the class counts
(834 closed, 862 open).

### 1.5 Currently used models

Table: Currently used models: face

| Model | What it does | Input | Size / speed | Status |
|---|---|---|---|---|
| MediaPipe face detector (BlazeFace) | Finds the face when it is lost | Camera frame, 128 px | 5.0 ms (Pi), only when the face is lost | On the Pi |
| MediaPipe face mesh, 478 points (LiteRT) | Tracks the face points every frame | Face crop, 256 px | 13.5 ms (Pi), 30 fps | On the Pi |
| EAR / blink / PERCLOS rules | Eye closure, blinks, PERCLOS; DROWSY after 1.5 s | Face points | 0.4 ms for all rules (Pi) | On the Pi |
| Head pose + gaze rules | Looking away (on / off road); ignores eye closure when the head turns > 30° | Face points | Included in the 0.4 ms | On the Pi |

## Part 2: Phone, drink and eat model

### 2.1 Choices, in order

1. **Start with a ready COCO detector (YOLOv8n)** to test the rules before collecting data.
   Bigger models were tested on the same 210-frame clip; none was worth its cost (table 7).
   *Decision:* keep a small model and train it on in-car data.
2. **Try a ready State Farm classifier** (version 1 of this report). Dropped: colour photos from
   the passenger side.
3. **Train YOLO26n on Open Images** photos converted to look like our camera.
   - *Why YOLO26n:* the newer version of the same small family, at the same size and speed;
     YOLO26 is also in the Hailo-8 model zoo, so the AI HAT can still run it.
   - *Result:* phone F1 0.825 on Open Images, but 0 % of phone-at-ear frames on a real clip.
     Dropped.
4. **Ear and mouth crop classifiers on 3MDAD.** Phone F1 0.933 on 3MDAD, but 0.00 in a live
   webcam test at the mirror angle. Dropped.
5. **Switch to SynDD as the main dataset** (why: section 2.3).
6. **Merge five sources into one detector** (det_v2b, 53,889 training images). Phone F1 0.717,
   vs 0.111 for the stock COCO model.
7. **det_v2d: gray-only training, 512 px, thresholds chosen on validation drivers.**
   - *Why:* to match the IR camera and cut false alarms.
   - *Result:* validation phone false alarms 36.1 → 5.2 per hour; test calls 80 % / 100 %,
     drinking 90 %. **Release model.** Ten more ideas were tried; none beat it (table 7).
8. **Live test on the Pi: det_v2d misses near-ear calls.** The phone score was 0.18 at the near
   ear vs 0.63 at the far ear, because the hand hides the phone.
9. **Action classifier + phone checks (v2)** for calls and texting.
   - *How it works:* it names the driver's action from an upper-body crop. A call needs a phone
     seen at the ear; texting needs a phone seen in the lap.
   - *Why:* it does not need to see the phone itself, so a hidden phone still counts.
   - *Result, same clips:* F1 **0.805 vs 0.543** for det_v2d. **Runs on the Pi.**
10. **Drinking: hand-at-mouth crop classifier.**
    - *Why:* cup boxes came from a teacher model that missed many cups. Checking "is the hand at
      the mouth holding a cup?" is simpler.
    - *Result (IR-4, infrared test):* F1 **0.878 vs 0.735** for det_v2d; 3 false alerts
      instead of 11. Meets the target.
11. **Drinking on the Pi** with the same hand-at-mouth method (`held_food3`, 3 classes: cup,
    empty hand, food).
    - A daylight COCO cup detector in this path was dropped: it took the stream from 23–30 fps
      down to about 12 fps.
    - A taller crop centred on the hand was added, because the old crop cut off the bottle.
12. **Eating.** Every route was tried; none reaches the target (table 7). The best, a temporal
    model, reaches F1 0.634. **Experimental, switched off.**

### 2.2 Dropped and why

This section lists every model, method and dataset that was tried and not kept. For each, the
table gives its specifications (type and input, size or speed), the measured result, and the
reason it was dropped. A change was kept only if it improved the validation drivers; test
drivers were scored once at the end.

Table: Phone, drink, eat: dropped models and methods

| Option | Type / input | Size / speed | Result | Why it was dropped |
|---|---|---|---|---|
| Bigger COCO models (YOLOv8s, YOLO11n, YOLO11x) | Detectors, 80 classes | 87 / 64.9 / 263 ms (PC) | Phone in 44 / 28 / 45 of 210 frames (YOLOv8n: 38, 23.6 ms) | Up to 11× slower for 7 more frames; no COCO class for snacks |
| State Farm classifier | YOLOv8n-cls, 224 px | 5.8 MB; ~11 ms (PC) | ~99 % claimed by its model card, never measured on our data | Colour photos from the passenger side; our camera is IR at the mirror |
| YOLO26n on Open Images only | Detector, 512 px | — | F1 0.825 on photos; 0 % at the ear on a real clip; phone found in 21.7 % of normal SynDD frames | Photos do not transfer to a real cabin |
| Ear crop classifier (3MDAD) | YOLO26n-cls, 160 px | 2.9 ms (PC) | F1 0.933 on 3MDAD; phone probability 0.00 live (webcam at the mirror angle) | 3MDAD's camera is low on the dashboard, 30–45° to the side; from the mirror angle the hand hides the phone |
| Mouth crop classifier (3MDAD) | YOLO26n-cls, 96 px | 1.1 ms (PC) | Drink F1 0.876 on 3MDAD; live it called a cup "food" in 48 % of drinking frames | Wrong camera angle again |
| Hands + pose + crop-classifier setup | Three models + rules | 12.2 fps (PC) | — | One detector + three rules ran at 33 fps on the same frames |
| det_v2b | YOLO26n, 416 px | 22 ms (PC) | F1 0.717; 36.1 false alarms per hour (validation) | det_v2d cut false alarms to 5.2 per hour |
| det_v2c (hard negatives, label fixing) | YOLO26n, 416 px | — | 13.7 false alarms per hour on test (det_v2b: 1.7) | More false alarms |
| Tracking weak boxes | Rule on det_v2d | — | False alarms 5.2 → 27–38 per hour | Also keeps false boxes alive |
| Temporal model on det_v2d outputs | 1D CNN, ~3 s | — | Eating only at 9–64 false alarms per hour | Worse on phones |
| Second pass on a zoomed crop | det_v2d twice | 26 → 18 fps (PC) | Right ear 70 % vs 80 %; 15.4 drink false alarms per hour | Worse and slower |
| SynDD A2 pseudo-labels | det_v2d retrained | — | Texting 47 % → 40 %; false alarms 5.2 → 6.9 per hour | Labels too noisy |
| Copy-pasted phones | det_v2d retrained | — | False alarms 5.2 → 41 per hour | Taught the model to fire near the ear |
| SAM 2 recovered boxes | det_v2d retrained | — | False alarms 5.2 → 20.6 per hour | More false alarms |
| Extra SynDD camera views | det_v2d retrained | — | False alarms 5.2 → 24.1 per hour | Other angles teach wrong shapes |
| Fisheye-trained det_v2h | YOLO26n, 512 px | 9.2 MB | Test false alarms 0 → 6.9 per hour | Worse on test; kept as a backup for the real lens |
| det_v2d for calls and texting | YOLO26n, 512 px | ~45 ms (Pi, INT8) | F1 0.543 vs 0.805 for v2; 22.4 false alarms per hour | Hand hides the phone; steering wheel read as a phone |
| Action v1 (no lap check) | YOLO26n-cls, 224 px | 2.4 ms (PC) | 14.5 false alarms per hour on SynDD (v2: 0) | Too many texting / drinking false alerts |
| Larger action model ("s") | YOLO26s-cls, 224 px | ~3× slower | 38.7 vs 14.5 false alarms per hour on SynDD | Not better, slower |
| Extra "smoking" class | YOLO26n-cls, 8 classes | — | Smoking false alarms 7 → 7; SynDD texting 18 → 11 of 41 | Worse elsewhere |
| Lip-movement (talking) check | Rule | — | Never added call recall | No gain |
| det_v2d for drinking | YOLO26n, 512 px | ~45 ms (Pi) | F1 0.735; 11 false alerts (IR-4: 3) | More false alerts, and too slow next to v2 |
| COCO cup detector in the drinking path | YOLO26n, 320 px | 9.8 MB | Stream fell to ~12 fps | Removing it restored 23–30 fps |
| Strong camera simulation (drinking) | Training change | — | False alarms 1.09 → 3.26 per hour (validation) | More false alarms |
| All 5,310 phone negatives (drinking) | Training change | — | Recall 14 → 12 of 15 (validation) | Lost recall |
| Eating by object boxes | det_v2d | — | Only 3 SynDD training frames show food | Food is almost never visible from the mirror |
| Eating by hand-to-mouth + chewing rule | Rule | — | 0 / 19 | Too weak |
| Eating from more public data (EatSense, Drive&Act mirror IR) | Frame classifier | — | Eating AUC 0.30 on new drivers (0.5 = chance) | Too few drivers eating on camera |

Table: Phone, drink, eat: datasets not used

| Dataset | Modality / view | Size | Why it was dropped or not used | Result |
|---|---|---|---|---|
| SynDD dashboard / side views | Gray, dashboard and side window | 20 drivers | Other camera angles taught wrong shapes | False alarms 5.2 → 24.1 per hour |
| SynDD A2 | Gray, mirror | 15 drivers (10 in a later count) | No labels; pseudo-labels too noisy | Texting 47 % → 40 % |
| State Farm | RGB, passenger side | 22,424 images | Wrong camera angle | — |
| AUC | RGB, side | about 44 drivers | Wrong camera angle | — |
| Drive&Act (until labels were found) | NIR, inner mirror | 15 drivers | Labels were missing at first | Later used for eating: no transferable signal |
| DMD, 100-Driver | IR + RGB | — | Requested, never received | — |

### 2.3 Data

Table: Phone, drink, eat: datasets used

| Dataset | Modality | Size | Classes | Used for |
|---|---|---|---|---|
| SynDD A1, mirror view | Gray (monochrome daylight, by pixel check) | 69 drivers, 18,318 labelled frames | calls, texting, drinking, eating, normal, look-alikes | Main training and test |
| Open Images V7 | RGB photos | 16,996 photos | phone, drink, food | Object appearance |
| Roboflow DMS_Project | IR + RGB | 10,198 images | phone, drinking, eating | Detector training |
| Roboflow ADMS_FINAL_3 | RGB | 2,698 images | phone, drinking | Detector training |
| EBDD | RGB → gray | 13 drivers, 2,093 frames | calls, texting, eating | Training and test |
| 3MDAD front | RGB → gray | 50 drivers, 650 clips | 16 actions | det_v2d test; v2 training (35 drivers) |
| DAD | **Real IR** | 3 drivers, 66 min normal driving | calls, texting, drinking | Test only |

**Why SynDD is the main dataset.**
- **Same camera position:** its camera sits at the rear-view mirror, like ours. Every other
  driver dataset we could get was filmed from another angle (3MDAD low on the dashboard; State
  Farm and AUC from the passenger side; EBDD through the windshield).
- **Same look:** the video is gray, like our IR camera at night.
- **Enough people and the right labels:** 69 drivers with time-stamped labels for exactly our
  behaviours (calls at each ear, texting, drinking, eating, normal) plus look-alikes (talking,
  yawning, hand on head).
- **Proof:** training on photos alone found the phone at the ear in 0 % of real frames; after
  SynDD, det_v2b found it in 71.5 % / 91.6 %. Adding other SynDD camera angles raised false
  alarms from 5.2 to 24.1 per hour, which confirms the camera angle matters most.

- **Splits** (by driver):

  Table: Splits (by driver)

  | Dataset | Train | Validation | Test |
  |---|---|---|---|
  | SynDD | 49 drivers (13,385 frames) | 10 (2,534) | 10 (2,399) |
  | 3MDAD (v2) | 35 drivers | — | 15 drivers |
  | DAD | — | — | 3 drivers |

- **Detector set:** 53,889 train / 6,557 val / 4,780 test images; training boxes: phone 30,193,
  drink 47,605, food 24,786; includes 7,010 gray copies and 7,913 copies with a hand pasted over
  the phone.
- **SynDD training frames per action:** phone at ear 4,424, texting 2,803, drinking 409, eating
  3, normal 1,158, look-alikes 4,588.
- **Labels:** boxes come from a teacher model (YOLO26m at 1280 px; YOLO-World for food); a box is
  kept only if it matches the action label. Roboflow boxes over 12 % of the image (8 % for
  drinks) are removed. Box format: YOLO (class, x, y, w, h).
- **Preprocessing:** frames every 0.5 s in actions and 1.5 s in normal driving; all images gray;
  detector 512 px; action crops 224 px; phone and cup crops 128 px with a contrast stretch.
- **Augmentation:** mosaic, flip, zoom ±50 %, shift ±10 %, rotate ±5°, brightness ±40 %; light
  camera simulation for the drinking model.

### 2.4 Results

**Specifications.** Every model in the comparison, with the same fields.

Table: Phone, drink, eat: specifications

| Model | Type | Input | Size | Speed |
|---|---|---|---|---|
| Stock YOLO26n (COCO) | Detector, 80 classes | Frame, 416 px | 9.7 MB | — |
| YOLO26n, Open Images | Detector, 4 classes | Frame, 512 px | — | — |
| Ear crop classifier (3MDAD) | YOLO26n-cls, 3 classes | Ear crop, 160 px | — | 2.9 ms (PC) |
| Mouth crop classifier (3MDAD) | YOLO26n-cls, 3 classes | Mouth crop, 96 px | — | 1.1 ms (PC) |
| det_v2b | YOLO26n, 3 classes | Frame, 416 px | — | 22 ms (PC) |
| det_v2d | YOLO26n, 3 classes, 2.5 M parameters | Frame, 512 px gray | 9.3 MB (INT8 2.8 MB) | 28.3 ms (PC); ~45 ms (Pi, INT8) |
| Action classifier (v2) | YOLO26n-cls, 7 classes, INT8 | Upper-body crop, 224 px | 1.6 MB | 2.4 ms (PC); ~5.3 ms (Pi, estimate) |
| Ear phone check (v2) | YOLO26n-cls, 2 classes, INT8 | Ear crop, 128 px | 1.6 MB | 1.1 ms (PC); ~2.4 ms (Pi, estimate) |
| Lap phone check (v2) | YOLO26n-cls, 2 classes, INT8 | Lap crop, 128 px | 1.6 MB | 1.3 ms (PC) |
| IR-4 cup model | YOLO26n-cls, 2 classes | Hand-at-mouth crop, 128 px | — | 1.13 ms (PC) |
| held_food3 (on the Pi) | YOLO26n-cls, 3 classes | Hand-at-mouth crop, 128 px | 6.2 MB | — |
| Eating temporal model | GRU over 7 crops (~2.1 s) | IR-3 crop features | — | +1.18 ms per crop (PC) |

**Per image.** One frame or crop at a time.

Table: Phone, drink, eat: per-image results

| Model | Test set | Accuracy | Precision | Recall | F1 | Decision |
|---|---|---|---|---|---|---|
| Stock YOLO26n (COCO), phone | SynDD test drivers | n/a | 0.71 | 0.06 | 0.111 | Baseline |
| YOLO26n Open Images, phone | Open Images test | n/a | 0.82 | 0.83 | 0.825 | Dropped |
| det_v2b, phone | SynDD test drivers | n/a | 0.77 | 0.67 | 0.717 | Dropped |
| det_v2d, phone | SynDD validation drivers | n/a | 0.818 | 0.628 | 0.711 | Release; off on the Pi |
| Ear crop classifier (3MDAD), phone | 3MDAD test drivers | 92.2 % | 0.963 | 0.905 | 0.933 | Dropped |
| Mouth crop classifier (3MDAD), drink | 3MDAD test drivers | 91.7 % | 0.887 | 0.865 | 0.876 | Dropped |
| Ear crop classifier (SynDD), phone | SynDD test drivers | 93.3 % | 0.983 | 0.867 | 0.921 | Off; idea reused in v2 |
| Mouth crop classifier (SynDD), drink | SynDD test drivers | 83.4 % | 1.000 | 0.771 | 0.871 | Not used |
| Lap phone check (v2), threshold 0.5 | SynDD validation drivers | 82.2 % | 0.953 | 0.490 | 0.647 | **On the Pi** |

- **n/a:** accuracy needs correct "nothing here" decisions, which a box detector does not make;
  its quality is precision, recall and F1 on the boxes.
- Accuracy of the crop classifiers is over all their classes; precision, recall and F1 are for
  the phone or drink class.
- The action classifier is scored per alert below (its per-frame accuracy is 0.67 on SynDD, 0.68
  on 3MDAD). The ear phone check scores 98.4 % accuracy on SynDD validation crops.

**Per alert.** Over whole clips, the way the Pi works. Phone: 540 test clips (SynDD 276, 3MDAD
225, DAD 39; 5.0 h of video). Drinking: 315 infrared clips (SynDD 276, DAD 39; 2.2 h). Eating:
276 SynDD clips (0.9 h).

Table: Phone, drink, eat: per-alert results (same clips for every model)

| Model | Behaviour | Accuracy | Precision | Recall | F1 | False alarms | False alarms / h | Decision |
|---|---|---|---|---|---|---|---|---|
| Never alert (baseline) | phone use | 72.0 % | — | 0 | 0 | 0 | 0 | — |
| det_v2d | phone use | ≥ 69.4 % | 0.467 | 0.649 (98/151) | 0.543 | 112 | 22.4 | Replaced |
| **Action v2** | phone use | ≥ 89.4 % | 0.831 | 0.781 (118/151) | **0.805** | 24 | 4.8 | **On the Pi** |
| Action v2 | calls only | ≥ 98.0 % | 0.889 | 0.973 (72/74) | 0.929 | 9 | 1.8 | On the Pi |
| Action v2 | texting only | ≥ 90.6 % | 0.697 | 0.597 (46/77) | 0.643 | 20 | 4.0 | On the Pi |
| Never alert (baseline) | drinking | 93.7 % | — | 0 | 0 | 0 | 0 | — |
| det_v2d | drinking | ≥ 95.9 % | 0.621 | 0.900 (18/20) | 0.735 | 11 | 5.0 | Replaced |
| **IR-4 cup model** | drinking | ≥ 98.4 % | 0.857 | 0.900 (18/20) | **0.878** | 3 | 1.4 | **Best** |
| Never alert (baseline) | eating | 93.1 % | — | 0 | 0 | 0 | 0 | — |
| Eating temporal model | eating | ≥ 94.6 % | 0.591 | 0.684 (13/19) | 0.634 | 9 | 10.0 | Experimental |

- Precision = caught ÷ (caught + false alerts), using the false-alert lists in the result files.
- For phone use, any phone alert during a phone clip counts as correct.
- False alarms per hour are over all test video for that behaviour.

**Our choice and why.**
- **Calls and texting: Action v2.**
  - It has the highest F1 on the same 540 clips (0.805 vs 0.543), with a fifth of the false
    alarms (24 vs 112). It is under the 5 per hour target (4.8).
  - Its weak point is texting with the phone below the camera (recall 0.597).
- **Drinking: the hand-at-mouth cup classifier.**
  - Same recall as det_v2d (18 of 20), but 3 false alerts instead of 11, so F1 0.878 vs 0.735.
    It meets the target.
  - It also runs without the 45 ms box detector, which the Pi cannot afford next to v2.
- **Eating: no model is good enough.** The best F1 is 0.634, with 10 false alarms per hour,
  mostly from yawning. Eating stays off.

### 2.5 Current state

- **On the Pi:**
  - The v2 action classifier gives call and texting alerts. The call alert also fires when the
    ear check sees a phone in most of the last 2 s.
  - Drinking is detected live with the hand-at-mouth cup classifier (`held_food3`) and shown on
    the dashboard. The stream runs at about 20+ fps.
  - Fusion does not yet raise a drinking alert.
- **Known gaps:**
  - A matte black flask at the lips is missed: object score 0.29 against a 0.5 threshold. This is
    an infrared look the training cups did not have.
  - `held_food3` has not been scored on the infrared test set; the 18 / 20 result above is for
    IR-4, the same method with 2 classes.
  - Eating is not reported.
- **Next:**
  1. Score `held_food3` on the infrared test set.
  2. Record our own drivers with the Pi camera, including dark bottles.
  3. Calibrate the fisheye lens.
  4. Measure the Pi with all models running together.

### 2.6 Currently used models

Table: Currently used models: phone, drink and eat

| Model | What it does | Input | Size / speed | Status |
|---|---|---|---|---|
| Face mesh (shared with Part 1) | Places the upper-body, ear, lap and hand crops | Camera frame | Shared with Part 1 | On the Pi |
| Action classifier (YOLO26n-cls, INT8) | Names the action: normal, call, texting, drinking, eating, hand on face, other | Upper-body crop, 224 px gray | 1.6 MB; ~5.3 ms (Pi, estimate) | On the Pi (calls, texting) |
| Ear phone check (YOLO26n-cls, INT8) | Confirms a call: phone seen at an ear | Ear crops, 128 px | 1.6 MB; ~2.4 ms per ear (Pi, estimate) | On the Pi |
| Lap phone check (YOLO26n-cls, INT8) | Confirms texting: phone seen in the lap | Lap crop, 128 px | 1.6 MB; 1.3 ms (PC) | On the Pi |
| YOLO26n-pose | Wrist position for the hand-at-mouth check | Camera frame, 320 px | 11.2 MB; ~6.7 times per second | On the Pi |
| Cup classifier `held_food3` (YOLO26n-cls) | Drinking: cup / bottle, empty hand or food at the mouth | Hand-at-mouth crop, 128 px | 6.2 MB | On the Pi (display only) |
| Eating temporal model (GRU) | Eating from ~2 s of hand-at-mouth crops | IR-3 crop features | +1.18 ms per crop (PC) | Experimental, not on the Pi |
| det_v2d box detector (YOLO26n) | Phone / drink / food boxes | Frame, 512 px gray | 2.8 MB INT8; ~45 ms (Pi) | Kept for comparison; off on the Pi |

## Part 3: Heart rate / HRV model

### 3.1 Choices, in order

1. **First design: MAX30102 wristband → ESP32 → Pi, with every calculation on the Pi.**
   - *Signal path:* 0.5–5 Hz filter, adaptive peak detector, beat intervals 300–2,000 ms,
     60 s feature window.
   - *Result:* heart-rate error **0.51 bpm** against ECG (BIDMC record; p95 1.71 bpm; target
     3 bpm); ≤ 0.05 bpm across a 26× change in packet size; 1.31 % of one Pi core, about 109 MB.

   a) **Validate heart rate first, then train fatigue.** A fatigue score is only as good as the
      beats under it, so the clinical BIDMC record was used before any fatigue data.

   b) **Bad signal → no fatigue score, never a guess.** Across 8 fault types (motion, clipping,
      contact loss, packet loss and others), 0 fatigue scores were sent on a bad signal.

   c) **Logistic regression for the fatigue score:** small enough for the Pi and gives calibrated
      probabilities. On MPD-DF it also beat a random forest (AUROC 0.719 vs 0.641).

2. **Packet-loss fix.** A gap used to wipe the beat history. Before the fix, heart-rate output
   fell from 70 % to 10 % of windows at 5 % packet loss; after it, there is no drop up to 5 %
   loss, and about 31–33 % of windows at 10 % loss and above.
3. **The chosen sensor (MAX30102): specifications, disadvantages, and why it was replaced by a
   Garmin watch.**

   Table: Wearable sensors: specifications

   | Item | MAX30102 wristband (Project 1 plan) | Garmin Forerunner 265 (used now) |
   |---|---|---|
   | Sensor | Optical PPG, red + IR channels | Optical wrist heart-rate sensor |
   | Output | Raw PPG, 18-bit samples at 100 Hz | Heart rate 1 per second, beat intervals (0–4 per packet), wrist motion, skin contact |
   | Link to the Pi | I2C to an ESP32-C3, then Bluetooth (our own firmware) | Bluetooth, through our watch app (packet ≤ 20 B, 1 per second) |
   | Extra parts needed | ESP32-C3, battery, strap, case, vibration motor | None: battery, strap, vibration and accelerometer built in |
   | Cost | 95–520 EGP (sensor only) | Existing watch |
   | Status | Never built as a wearable | Streaming to the Pi |

   *Disadvantages of the MAX30102 that led to replacing it:*
   - **It is only a sensor chip.** A wearable needs an ESP32-C3, battery, strap, case and our own
     Bluetooth firmware, and it was never built.
   - **No motion sensor.** Steering and road vibration can make optical readings unusable, and the
     chip cannot tell when that happens. The watch reports wrist motion and skin contact, so bad
     readings can be thrown away.
   - **No vibration.** The plan needed a separate vibration motor; the watch vibrates on the
     wrist.
   - **A better sensor would not fix the result.** Even perfect chest ECG (MPD-DF, below) does not
     detect fatigue better than time spent driving.

   The Garmin is a proof-of-concept sensor for the prototype. Only generic wearable inputs are
   used (1 Hz heart rate, beat intervals when available, wrist motion).
4. **Garmin watch app → Pi.** The built-in heart-rate broadcast was dropped: it carried beat
   intervals in 0 of 217 messages. A custom watch app sends them with 0 packets lost.
   - *Result (5-min resting session):* HR 68.4 bpm, RMSSD 43.4 ms, normal resting values.
   - The wrist sensor sends beats in bursts: 156 of 321 packets carried no beats.
5. **Fatigue model on WESAD** (stress vs baseline, 15 subjects): AUROC **0.545**, chance level.
   Dropped (section 3.2).
6. **Fatigue model on MPD-DF** (real driving fatigue, 47 drivers), the same 60 s features as the
   Pi, leave-one-driver-out.
   - *Result:* heart rate alone F1 **0.173**; a model that only knows the time spent driving
     reaches F1 **0.277**, and heart rate adds nothing on top of it.
   - Typical first drowsiness comes around minute 91 of the drive, so heart signals mostly track
     time on task.
7. **Forecasting fatigue 5–15 minutes ahead** was also tested: heart rate AUROC 0.45–0.57 vs
   0.81–0.83 for drive time; detrended heart rate and CNN / GRU models failed too.
8. **Decision: heart rate is not a fatigue detector.** Its live roles are now:
   - a vital-sign check in the emergency path;
   - a quality gate;
   - a fatigue score logged in the background only (weight 0, never acted on);
   - a break reminder after 2 h of driving, labelled as time on task.

   Fusion never alerts on heart rate alone.

### 3.2 Dropped and why

The table lists each dropped option with its specifications and the result that decided it.

Table: Heart rate / HRV: dropped options, specifications and results

| Option | Type / input | Result | Why it was dropped |
|---|---|---|---|
| MAX30102 wristband | Optical PPG chip, red + IR, 100 Hz, I2C + ESP32 | Never built as a wearable | Needs a full custom device; no motion or contact sensing; replaced by the Garmin watch |
| Garmin built-in heart-rate broadcast | Bluetooth heart-rate service | Beat intervals in 0 of 217 messages | Heart rate only, so no HRV |
| Windows laptop as the receiver | Bluetooth on Windows | Watch service never advertised | Receiver moved to the Pi |
| Removing scipy to save memory | Pure-numpy filter | CPU 1.97 % → 3.27 % of a core | Over the 2 % limit |
| Filling gaps in beat intervals | Interpolation | Would invent variability that was never measured | RMSSD / SDNN need ≥ 3 real intervals |
| Signal quality as a model feature | Feature design | Model could learn motion as "fatigue" | Quality blocks the output instead (0 leaks in 8 fault types) |
| Random forest (Project 1 plan) | 7 HRV features | AUROC 0.641 vs 0.719 for logistic regression (MPD-DF) | Lower and heavier |
| WESAD fatigue model | Logistic regression, 7 features | AUROC 0.545; balanced accuracy 0.506 | Chance level: lab stress is not driving fatigue |
| Heart rate as a fatigue detector (MPD-DF) | Logistic regression, 2 features | F1 0.173 vs 0.277 for drive time alone | Adds nothing beyond time spent driving |
| HR or HRV fatigue forecasting | Logistic, CNN / GRU | AUROC 0.45–0.57 vs 0.81–0.83 for drive time | Does not beat the clock |
| Chest strap reference | ECG sensor | — | Parked: clean ECG does not beat time either |

### 3.3 Data

Table: Heart rate / HRV: datasets

| Dataset | Type | Size | Labels | Used for |
|---|---|---|---|---|
| BIDMC (record 01) | Wrist PPG + ECG | 480 s, 60,001 samples | Heart rate from ECG | Heart-rate accuracy |
| Synthetic signal | Generated PPG with known beats | 50–120 bpm scenarios | True beats | Accuracy under packet sizes and faults |
| WESAD | Wristband beat intervals | 15 subjects, 421 windows | Baseline vs stress | First fatigue model (dropped) |
| **MPD-DF** | Chest ECG in a 2 h driving simulator | 50 drivers (47 usable), 47,504 windows | Physician fatigue ratings 0–4 from EEG | Fatigue model test (main) |
| Own Garmin session | Watch beat intervals | 5 min, 321 packets | — | Live pipeline check |

**Chosen datasets and why.**
- **BIDMC** has an ECG reference recorded at the same time as the PPG, so it measures heart-rate
  error directly.
- **WESAD** was the dataset chosen in Project 1. It was dropped because its labels are lab
  stress, not driving fatigue, it uses a different wristband, and it has only 15 subjects; the
  result was chance level (AUROC 0.545).
- **MPD-DF** was chosen to replace it because it has:
  - the right label: driving fatigue rated by physicians from EEG;
  - enough drivers: 50, each driving 2 h;
  - raw ECG, which gives the cleanest possible beats (an upper bound for any wrist sensor);
  - an open licence (CC BY 4.0).

  UL-DD was rejected because its files are restricted. MPD-DF's face video is not public, so it
  cannot train camera and heart rate together.
- **Own Garmin logs** check that the real watch stream works.

- **Split:** leave one driver out (MPD-DF) or one subject out (WESAD): train on all others, test
  on the one left out, repeated for each.
- **Preprocessing:** beat intervals outside 300–2,000 ms rejected, never filled in; 60 s windows
  every 5 s; Garmin, WESAD and MPD-DF beats go through the same code as the Pi.
- **Features:**
  - HRV model: mean HR, HR slope, median interval, log RMSSD, SDNN, pNN50, CVNN.
  - Current background score: HR change from the driver's first 5 min, and HR trend over 10 min.
- **Labels (MPD-DF):** awake (0) vs drowsy (2 and above); label 1 dropped as unclear. 6.6 % of
  windows are drowsy.

### 3.4 Results

**Heart-rate measurement.**

Table: Heart rate: measurement results

| Part | Test data | Result | Decision |
|---|---|---|---|
| Heart-rate signal path | BIDMC vs ECG | Error 0.51 bpm (p95 1.71); 1.31 % CPU, 109 MB | **Used** |
| Heart-rate signal path | Synthetic, 26× packet sizes | Error ≤ 0.05 bpm | Used |
| Fault handling | 8 fault types | 0 fatigue scores on a bad signal | Used |
| Garmin watch app → Pi | Own 5-min session | 0 packets lost; HR 68.4 bpm, RMSSD 43.4 ms | **Used (live wearable)** |

**Fatigue models.** Same metrics as the vision models. MPD-DF: 47,504 windows, 47 drivers,
leave one driver out, threshold 0.7.

Table: Heart rate / HRV: fatigue model specifications and results

| Model | Type / input | Accuracy | Precision | Recall | F1 | False alarms | AUROC | Decision |
|---|---|---|---|---|---|---|---|---|
| Never "drowsy" (baseline) | — | 93.4 % | — | 0 | 0 | 0 % | 0.5 | — |
| WESAD model | Logistic, 7 HRV features | 50.6 % (balanced) | 0.503 (average) | — | — | — | 0.545 | Dropped |
| HR-only score (background) | Logistic, 2 HR features | 88.9 % | 0.171 | 0.176 | 0.173 | 6.1 % | 0.761 | Logged only |
| Drive time only (control) | Logistic, 1 feature | 89.1 % | 0.247 | 0.314 | **0.277** | 6.8 % | 0.824 | Comparison |

- Accuracy is below the "never drowsy" baseline for both real models, because only 6.6 % of
  windows are drowsy. F1 and AUROC show the real difference.
- AUROC is the average over the 34 drivers who became drowsy. It shows how well the score ranks
  drowsy above awake windows (0.5 = chance, 1.0 = perfect).
- The WESAD model file records only balanced accuracy, average precision and AUROC; its
  precision, recall and F1 were not saved.

### 3.5 Current state

- **What heart rate does now:** a quality-gated heart-rate stream from the Garmin watch to the
  Pi. It is used for the vital-sign check in the emergency path, as a quality gate, and as a
  background fatigue score with weight 0.
- **What it does not do:** detect or confirm fatigue. Fusion never alerts on heart rate alone,
  because on 47 drivers heart rate added nothing beyond the time spent driving.
- **Privacy:** the Pi saves no heart data; trip heart rate is kept on the phone only, with a
  setting to turn it off.
- **Next:**
  1. A paired test with volunteers: camera alone vs camera + watch, at the same sensitivity.
  2. Use the watch's motion signal to mark unreliable readings.
  3. Measure the Pi with all three models running together.

### 3.6 Currently used models

Table: Currently used models: heart rate / HRV

| Model | What it does | Input | Size / speed | Status |
|---|---|---|---|---|
| Garmin watch app | Sends heart rate, beat intervals, wrist motion and skin contact over Bluetooth | Watch sensors | 1 packet per second, ≤ 20 B | Live wearable |
| Pi receiver + heart-rate stream | Places each sample on the Pi clock; heart rate, quality, change from baseline, trend | Watch packets, 10-min window | O(1) per packet | On the Pi |
| Vital-sign and quality rules | No pulse or HR < 40 / > 150 shortens the emergency countdown; bad quality turns heart input off | Heart rate + quality | — | On the Pi |
| HR-only fatigue score | Background fatigue score, logged only | HR change from first 5 min, 10-min trend | 2 weights (JSON) | Logged, weight 0 |
| Break reminder | Reminder after 2 h of driving | Drive time | — | On |
