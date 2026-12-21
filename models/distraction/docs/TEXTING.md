# Texting v3

Detects a driver texting on a phone, from the IR cabin camera. Written from scratch after v2
was removed (decision D33, 2026-11-23). Code: `src/rtdms_distraction/texting.py`, config
`configs/texting.yaml`, tools `scripts/texting_*.py`, tests `tests/test_texting*.py`.

## Why v2 failed and what v3 changes

| v2 (removed) | Problem on the Pi | v3 |
|---|---|---|
| One 7-class classifier on the whole upper body says "texting" | Said texting while the driver just sat: it learned other datasets' scenes, not phones | The network answers one narrow question: **is there a phone in this hand?** (crop around the hand only) |
| Trained on SynDD / 3MDAD / EBDD cameras | Domain gap to the fisheye IR camera at the mirror | Trained on **this camera's** recordings (guided protocol below) |
| "Lap" crop fixed under the chin, weak labels | Positive even when the phone had left the crop | Crop follows the **pose wrist**, so the hand is always in the crop |
| No check that the driver looks at the phone | Holding a phone = texting | Needs **look-down** (head pitch or gaze vs the driver's own baseline) |
| Crop code in research scripts, separate from runtime | Train / run mismatch risk | One `hand_crop()` for building the dataset and for the Pi |

## How it decides

Per pose sample (~6.7 / s, shared with the drinking check's pose when `--held` runs):

1. **Hands.** YOLO26n-pose wrists, moved 0.35 × forearm past the wrist onto the palm.
2. **Texting zone** (face-height units): 0.25–5 below the chin, within 2.5 of the face centre
   sideways, at least 1.0 from the mouth. The ear is the call check's job; the mouth is
   drinking.
3. **Phone in hand.** 128 px crop (1.4 face heights) around each zone hand → YOLO26n-cls
   phone / no_phone → `phone_p` = the highest P(phone).

Per face frame: **look-down** = pitch ≥ 12° or gaze-down ≥ 0.20 (blendshape) / 0.10 (iris) above
the driver's median of the first 10 s with a face.

Over the last 1.5 s:

- **ON:** ≥ 60 % of pose samples have P(phone) ≥ 0.6, and ≥ 25 % of face frames look down.
- **OFF:** ≤ 30 % of samples have a phone. After it goes off, a new onset needs 3 s.

Output (`status.texting`): `texting` (true / false, **null when it cannot judge**), `score` (0–1),
`quality` (`ok`, `no_face`, `no_hands`, `warming_up`, `unavailable`), `phone_frac`,
`look_frac`, `look_down`, `phone_p`, `hands_in_zone`. With `--hybrid`, `status.hybrid.texting`
is set from v3, so the Pi runtime and fusion need no change.

**Divergence from the report:** the report gives a 1 s phone alert target. v3 needs about
1–1.2 s, because it waits for 60 % of a 1.5 s window. This is to avoid v2's false alarms.

## Step by step

Plan: **phase A** trains on public datasets and is tested on a PC; **phase B** adds 3–5 people
recorded with the Pi camera and is tested on the Pi.

### Phase A: public datasets, test on a PC

**A1. Get the data** (licences: research / education only; keep crops and models made from them
inside the project).

| Dataset | Use | Get it |
|---|---|---|
| **SynDD rear view** (AI City 2024 track 3, A1) | **Closest to our camera: infrared, at the rear-view mirror.** 69 drivers, Text (Right) / Text (Left), phone calls and look-alikes, split in `configs/syndd_split.json`. Rear-view MP4s + CSVs are ~93 GB | `scripts/fetch_syndd.py` (rclone, Google Drive), then `scripts/texting_convert_syndd.py`; AI City research licence |
| **Drive&Act, inner-mirror view** (KIT / Fraunhofer) | NIR camera at the rear-view mirror, 15 drivers, automated-driving car. `interacting_with_phone` = texting, plus many look-alikes (reading, writing, laptop, display, eating, drinking). Split in `configs/driveact_split.json` | driveandact.com (registration), then `scripts/texting_convert_driveact.py`; research licence |
| DMD (Vicomtech) | Real car, frame-level `texting_right` / `texting_left` / `phonecall_*` / `safe_drive` labels, 1280x720 RGB. Texting is only in session **s2** (car parked); s1 (real driving) and s3 (reach backseat) give negatives. Since 2026 only RGB is distributed and some participants were removed | dmd.vicomtech.org → Download → **Distraction**; CC BY-NC-ND 4.0 |
| Novel Driver Distractions Dataset (Mendeley, Ain Shams) | Raspberry Pi NoIR camera with IR LEDs (our kind of camera), 70 drivers, 10 classes | data.mendeley.com/datasets/ykmr99nrsg/2 (check that texting is one of the classes) |
| 100-Driver | 100 drivers, 5 cars, RGB + near-infrared, 22 classes | 100-driver.github.io |
| SynDD, 3MDAD, DAD, EBDD | Already on the training PC (`D:\rtdms-data`); DAD is real IR | Write a `<video>.labels.csv` (start,end,label) per clip |

**A2. Convert DMD labels** (writes `<video>.json` next to each RGB body-camera video):

```bash
python scripts/texting_convert_dmd.py D:/datasets/dmd --dry-run
python scripts/texting_convert_dmd.py D:/datasets/dmd
```

- Labels are made on the 3-camera mosaic. The converter moves them onto the body video with
  each file's `frame_shift`, the same rule as DMD's own DEx tool.
- Check one body video by eye at a texting segment's start time: the driver should be texting
  then. If the labels are still early or late, run again with `--offset FRAMES`.
- File names and the sync rule come from DMD's README and tool code; the top-level JSON key is
  matched loosely. The converter says so when a file has no driver actions or no sync info.

**A2b. Convert SynDD labels** (writes `<video>.json` next to each rear-view video and prints
the driver split as `$sval` / `$stest`):

```bash
python scripts/texting_convert_syndd.py D:/rtdms-data/public/syndd
python scripts/texting_build_dataset.py D:/rtdms-data/public/syndd --stride 3 --val-subjects $sval --skip-subjects $stest --out data/texting_hands/syndd
```

- `--stride 3` runs the face mesh at 10 fps (the Pi's rate) and skips unlabelled time, so the
  ~22 h of training video take hours, not a day. Split it across two windows with
  `--only-subjects` if needed.

**A2c. Convert Drive&Act labels** (same reader as the eating work, texting label list; prints
`$dval` / `$dtest`):

```bash
python scripts/texting_convert_driveact.py D:/RTDMS_DataSet/iccv_activities_3s D:/RTDMS_DataSet/inner_mirror
python scripts/texting_build_dataset.py D:/RTDMS_DataSet/inner_mirror --stride 3 --val-subjects $dval --skip-subjects $dtest --out data/texting_hands/driveact
```

**A3. Build one crop folder per source** (image datasets: look up the class folder names first,
then map them):

```bash
python scripts/texting_build_dataset.py D:/datasets/dmd --val-subjects dmd_33,dmd_36 --out data/texting_hands/dmd
python scripts/texting_build_dataset.py --images D:/datasets/mendeley --map c0=normal,c1=texting_right,c3=texting_left,c2=phone_call --source mendeley --out data/texting_hands/mendeley
```

- The `c0=...` map above is only an example: the real folder names are in each dataset's readme.
- Add `--subject-regex` when image paths carry a driver id. Without it, every image goes to
  train.
- Texting crops are labelled with the IR phone detector (`--phone-check det`, default): a hand is a phone crop only if a detected phone is next to it, so a hand on the wheel is never one. The build prints how many texting frames were left out because no phone was found; if that is most of them, use `--phone-check side` (the hand the label names, by pose side) and look through `phone/`. Sort or delete `review/`. `no_face.txt` lists images where the face mesh found no face (usually a hand over the face or the head turned away).

**A4. Train on all sources together**

```bash
pip install -e ".[train]"
python scripts/texting_train.py data/texting_hands/dmd data/texting_hands/mendeley
```

**A5. Evaluate on the held-out DMD drivers** (videos; image datasets only give the classifier's
val accuracy in A4):

```bash
python scripts/texting_eval.py <folder with the val drivers' videos> --cache runs/texting/dmd_val.jsonl
python scripts/texting_eval.py --cache runs/texting/dmd_val.jsonl --sweep p_phone=0.5,0.6,0.7 on_frac=0.5,0.6,0.7 look_frac=0,0.25,0.4
```

**A6. Live test on the PC webcam**

```bash
python scripts/stream.py --profile laptop_webcam --no-rectify --roi full --hybrid --held --texting-v3 --no-detect --host 0.0.0.0
```

- Open http://localhost:8080 and sit normally for 10 s (baseline).
- Then text: the alert should come on within about 1.5 s.
- Check that each of these does **not** alert: holding the phone while looking ahead, looking
  down with empty hands, a phone call, drinking.

### Phase B: Pi camera, 3–5 people

1. Record on the Pi, at the final camera position:
   ```bash
   python scripts/record.py --subject P01 --scenario texting_A --guided texting --no-display
   ```
   Do 2 passes per person, by day and at night.
2. Build `data/texting_hands/own`. Keep 1–2 of these people for val only.
3. Retrain on everything:
   ```bash
   python scripts/texting_train.py data/texting_hands/dmd data/texting_hands/mendeley data/texting_hands/own
   ```
4. Evaluate on the held-out Pi people (the release gate below) and tune.
5. Ship the model:
   - Add `!models/texting_v3/` to `.gitignore` and commit the model folder and
     `configs/texting.yaml`.
   - Add `--texting-v3` to `CAMERA_ARGS` in `pi/src/rtdms_pi/sources.py` (a `pi/` change).
   - Measure FPS on the Pi with everything running.

## Release gate

| Check | Target |
|---|---|
| Texting segments caught, held-out drivers **recorded with the Pi camera** (phase B; DMD val is the phase A check) | ≥ 85 % (report: 85–90 %) |
| False alarms on non-texting segments | ≤ 2 / h, and **0** on `phone_hold_no_look`, `neg_hands_lap` and `neg_passenger_phone` in the by-label list |
| Median onset latency | ≤ 1.5 s |
| Recall by driver | no driver below 60 % (fairness: check across age, gender, glasses) |
| Pi 5, everything running (face + call + drinking + texting + stream) | ≥ 15 FPS, `vcgencmd get_throttled` = 0x0 |

## Evidence so far (2026-12-10, x86 container; no real data yet)

- Unit tests cover geometry, crop, baseline, temporal rule, detector wiring and eval scoring.
- **Plumbing only.** The train → export → runtime chain was run on a synthetic dataset. On
  non-saturated inputs, the NCNN and ONNX runtime probabilities match PyTorch to 4 decimals, so
  the preprocessing matches training.
- The builder, the evaluator (cache and sweep) and `stream.py --texting-v3` (with and without
  `--held`) were run on a still photo made into a video.
- Dataset tools: the DMD converter (labels and the mosaic → body frame shift, all three
  "which camera started first" cases) is tested on synthetic annotation files only (no real DMD
  file was available). Image mode found a face in 6 of 6 test photos, but only after adding a
  retry without the driver lock: the lock refused 2 photos that showed two people.
- Cost on x86: the classifier takes about 6 ms per pose sample for 2 hands. The rest of the
  time it costs nothing.
- **No accuracy number exists yet.** Every gate above is open until steps 1–4 are done with
  real drivers. No trained model is shipped, so `--texting-v3` stops at start-up with a
  "no texting model" message until step 3 has run.
