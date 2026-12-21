# Eating model (IR mirror camera)

Separate from drinking: the drinking check (`scripts/held_live.py`, `models/held_v1/`) is not
changed. Why and which data: [`docs/EATING_DATASETS.md`](../docs/EATING_DATASETS.md).

## How it works

| Part | File | What |
|---|---|---|
| Mouth model | `models/eating_v1/eat_mouth.onnx` | YOLO26n-cls, 128 px gray crop of the hand at the mouth → **food / cup / empty**. Same crop as the drinking check. |
| Rule | `src/rtdms_distraction/eating.py` `EatingRule` | A hand-at-mouth visit with more food than cup samples = **bite**; more cup = **sip**. Eating ON after 2 bites in 20 s, or 1 bite + chewing within 6 s. OFF after 15 s without bites and 5 s without chewing, or on a sip. |
| Chewing | `rules.ChewingDetector` (existing) | 0.8–2.5 Hz jaw rhythm, lips mostly closed (yawning and drinking fail it). |
| No overlap | `eating.resolve` | Drinking and eating are never reported together. Food seen at the mouth holds drinking back (the drinking model counts food as an object); a cup holds eating back. |
| Live | `scripts/eating_live.py`, `stream.py --eating` | Reuses the drinking check's wrists and crop (no second pose model). Off unless `--eating`. |

The Pi runtime (`pi/`) and `fusion/` still ignore eating and drinking; wiring them is a separate
change once the test numbers are in.

## Steps (on the PC, from `models/distraction`)

**0. Install** (training tools only; never on the Pi)

```bash
pip install -e ".[train,mediapipe,dev]"
```

**1. More frames.** Drive&Act eating / drinking / food handling are already in
`D:\rtdms-data\driveact`. Add hand-at-face negatives (the **empty** class):

```bash
python scripts/extract_frames.py driveact --src "D:\RTDMS_DataSet\iccv_activities_3s" --videos "D:\RTDMS_DataSet\inner_mirror" --every 0.2 --labels neg_hand_on_head,neg_reaching
```

and SynDD yawning / hand on head (the main false alarm last time) plus its eating and drinking,
into their own folder so no older SynDD manifest is mixed in:

```bash
python scripts/extract_frames.py syndd --src "D:\rtdms-data\public\syndd\A1" --out "D:\rtdms-data\eating_syndd\images\all" --every 0.3 --labels neg_yawning,neg_hand_on_head,eating,drinking
```

**2. Crops** (pose on every frame, keeps only hand-at-mouth frames)

```bash
python eating/build_crops.py D:\rtdms-data\driveact D:\rtdms-data\eating_syndd
```

Prints crops per split and class. Drive&Act drivers in `eating/split.json` (val: 5, 11; test:
3, 8, 13) never reach training; SynDD drivers all go to train.

**3. Train + export** to `models/eating_v1/`

```bash
python eating/train.py D:\rtdms-data\eating\crops
```

**4. Choose the rule settings on the val drivers** (whole videos, ~10 fps, like the Pi)

```bash
python eating/eval_events.py --ann "D:\RTDMS_DataSet\iccv_activities_3s" --videos "D:\RTDMS_DataSet\inner_mirror" --split val --sweep
```

Writes `models/eating_v1/eating_params.json`. The first run traces the videos (slow); later runs
reuse `D:\rtdms-data\eating\traces`.

**5. Test once** on the held-out drivers

```bash
python eating/eval_events.py --ann "D:\RTDMS_DataSet\iccv_activities_3s" --videos "D:\RTDMS_DataSet\inner_mirror" --split test
```

What to read in the result:

| Field | Meaning | Target |
|---|---|---|
| `eat_recall` | eating spans with an eating alert | ≥ 0.85 |
| `eat_fa_per_h` | eating alerts outside eating, per hour | ≤ 5 |
| `drink_caught` vs `drink_caught_raw` | drinking still caught after the resolve step | equal |
| `drink_during_eating_s_raw` → `drink_during_eating_s` | seconds the drinking alert showed during eating, before → after | → 0 |
| `eat_during_drinking_s` | seconds eating showed during drinking | 0 |

Do not tune on the test result; if it misses, change things using val and test again.

**6. On the Pi** (after step 5 looks right): copy `models/eating_v1/` and run

```bash
python scripts/stream.py --drowsiness --hybrid --held --eating --no-detect --mesh
```

Then the in-car check: a few real bites with one hand on the wheel at night
(`docs/IN_CAR_TEST_PROTOCOL.md`, test only).
