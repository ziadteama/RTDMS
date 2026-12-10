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

### 1. Record (Pi camera, car parked, 10+ drivers)

```bash
python scripts/record.py --subject P01 --scenario texting_A --guided texting --no-display
```

- About 5 minutes per pass.
- Do 2 passes per driver: one by day and one at night (`--lighting night`).
- Vary drivers by age, gender, glasses and left / right hand.
- The camera must sit where it will be used, at eye level.
- Each pass covers texting in the lap, at the wheel, one-handed and in bursts. It also covers
  the hard negatives:
  - phone held without looking at it;
  - phone in the holder;
  - empty hands in the lap;
  - gear stick and radio;
  - a cup held low;
  - glances at the speedometer;
  - a phone call;
  - a passenger texting.
- The `.json` sidecar holds the label timeline. For other clips, write `<video>.labels.csv`
  (`start,end,label`). Labels starting `texting` are positives. `phone_hold*` means a phone in
  the hand but not texting.

### 2. Build the hand-crop dataset (training PC)

```bash
python scripts/texting_build_dataset.py data/recordings --val-subjects P04,P09 --out data/texting_hands
```

- The split is by driver, never by frame.
- Sort `data/texting_hands/review/` by hand (two hands apart in a phone segment). Then look
  through a sample of every folder: weak labels are the usual cause of a bad model.

### 3. Train and export

```bash
pip install -e ".[train]"
```

```bash
python scripts/texting_train.py data/texting_hands
```

- Trains YOLO26n-cls at 128 px.
- Prints val accuracy and the confusion matrix.
- Exports NCNN + ONNX to `models/texting_v3/`.

### 4. Evaluate on held-out drivers (alert level) and tune

```bash
python scripts/texting_eval.py data/recordings_val --cache runs/texting/val.jsonl
```

```bash
python scripts/texting_eval.py --cache runs/texting/val.jsonl --sweep p_phone=0.5,0.6,0.7 on_frac=0.5,0.6,0.7 look_frac=0,0.25,0.4
```

Put the chosen values in `configs/texting.yaml`. Only tune on validation drivers. Keep some
drivers that are never used for tuning, and report the final numbers on them.

### 5. Run live

```bash
python scripts/stream.py --no-rectify --roi full --drowsiness --hybrid --held --texting-v3 --no-detect
```

The Pi's camera service arguments live in `pi/src/rtdms_pi/sources.py` (`CAMERA_ARGS`). Adding
`--texting-v3` there is a separate `pi/` change.

## Release gate

| Check | Target |
|---|---|
| Texting segments caught, held-out drivers | ≥ 85 % (report: 85–90 %) |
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
- Cost on x86: the classifier takes about 6 ms per pose sample for 2 hands. The rest of the
  time it costs nothing.
- **No accuracy number exists yet.** Every gate above is open until steps 1–4 are done with
  real drivers. No trained model is shipped, so `--texting-v3` stops at start-up with a
  "no texting model" message until step 3 has run.
