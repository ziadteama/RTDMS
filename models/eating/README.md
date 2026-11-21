# RTDMS eating recognition

Python component for recognizing NORMAL, EATING and DRINKING from a center-mirror NIR camera.
UNCERTAIN is reserved for runtime quality and evidence checks. The deployment target is
Raspberry Pi 5 CPU using ONNX Runtime. Fusion owns production alerts.

| Path | Purpose |
| --- | --- |
| `configs/` | Camera, dataset, inference and training defaults |
| `src/rtdms_eating/` | Shared preprocessing, configuration, logging and camera sources |
| `tests/` | Config, preprocessing, capture and dataset checks |
| `data/` | [Dataset preparation commands and outputs](data/README.md) |
| `docs/` | [Architecture](docs/ARCHITECTURE.md) and [work-package plan](docs/PLAN.md) |

From this directory, run the gates with the project's Python environment. The pytest config
adds `src/` to the import path.

```powershell
$python = 'C:\Users\youss\venvs\rtdms-train\Scripts\python.exe'
& $python -m pytest -q
& $python -m ruff check src tests scripts
& $python -m ruff format --check src tests scripts
```

Install Picamera2 via Raspberry Pi OS apt (`python3-picamera2`) when running the future Pi app.
The `pi` extra supplies ONNX Runtime.

## Baseline training and evaluation

Run from `models/eating/` in the training environment after WP2 has generated the frame and
stream manifests.

```powershell
python scripts/train.py --config configs/train.yaml --name mnv3_baseline
python scripts/evaluate.py --checkpoint runs/mnv3_baseline/best.pt --manifest 'D:\rtdms-data\eating\v1\frames_val.csv' --out runs/mnv3_baseline/eval_val
python scripts/evaluate.py --checkpoint runs/mnv3_baseline/best.pt --manifest 'D:\rtdms-data\eating\v1\streams_val.csv' --dump-probs --out runs/mnv3_baseline/eval_streams_val
```

`best.pt` is selected by validation macro-F1. Resume with
`python scripts/train.py --config configs/train.yaml --resume runs/mnv3_baseline/last.pt`.
To extend a completed run, increase `epochs` in the config. The cosine schedule then uses the
new horizon and the saved step count.

| Output | Contents |
| --- | --- |
| `best.pt`, `last.pt` | Best and latest epoch checkpoints, with training and RNG state |
| `train.log`, `history.csv`, `curves.png` | Progress, per-epoch results and training curves |
| `confusion_matrix.json`, `confusion_matrix.png` | Best validation epoch confusion matrix |
| `config.yaml`, `labels.json`, `metadata.json` | Resolved settings, class IDs, environment and dataset provenance |
| `metrics.json`, `metrics.md` | Labelled-frame metrics, including per-driver and per-modality accuracy |
| `probs.csv` | Manifest rows in input order, including UNLABELLED, with the three class probabilities for WP4 |

Repeat `--manifest` with `--dump-probs` to write one `<manifest-stem>_probs.csv` per stream
manifest. PNG plots use Matplotlib. CSV and JSON results are available if Matplotlib is absent.

## Event scoring

Replay the full validation probability dump through the filter configured in
`configs/inference.yaml`.

```powershell
python scripts/score_events.py --probs runs/mnv3_baseline/eval_streams_val/probs.csv --segments 'D:\rtdms-data\eating\v1\segments.csv' --split val --config configs/inference.yaml --out runs/mnv3_baseline/events_val
```

The command writes `events.json` and `events.md` with recall, precision, false alarms per hour,
detection delay, false-alarm attribution, UNCERTAIN time and driver/source breakdowns.
`--grace-s` defaults to 2 seconds. See the [event metric definitions](docs/ARCHITECTURE.md#event-scoring).

To tune on validation data, append
`--sweep '{enter_EATING: [0.55, 0.6], enter_DRINKING: [0.55, 0.6], min_on_s: [0.4, 0.6], ema_tau_s: [0.2, 0.4]}'`
or pass a YAML file with that mapping. Omitted grid keys use the inference config.
`sweep.csv` contains the Cartesian product and metrics. `best_params.json` records the best
full filter setting separately for each class, maximizing recall within `--fa-budget`
(default 5 FA/h), with ties going to the lower FA/h. Each class's selected setting can differ.

| Work package | Status |
| --- | --- |
| WP1 scaffold, preprocessing and camera interfaces | Done |
| WP2 dataset preparation | Code done, extraction and ROI review pending |
| WP3 training and evaluation | Code done, GPU training and verification pending |
| WP4 temporal filter and event scoring | Code done, runtime verification pending |
| WP5–WP7 webcam, ONNX and Pi deployment | Pending |
| WP8–WP9 targeted improvements and final integration | Pending |
