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

## Live applications

Place the exported ONNX model and JSON sidecar in `artifacts/`. The Windows test application
needs a HighGUI-enabled OpenCV build for the display. The webcam validates the live software
pipeline. Accuracy on the installed NoIR camera requires NIR recordings.

```powershell
python scripts/run_webcam.py --source video --video 'path/to/rear-view.mp4' --headless --max-seconds 20 --log runs/smoke.jsonl
python scripts/run_webcam.py --index 0 --log runs/webcam.jsonl
```

Video replay decodes in file order as fast as inference permits. EOF provides no further
evidence. Use `--max-seconds` or Ctrl+C to finish headless replay. Press `q` or Esc in the
live display. Both applications accept `--source synthetic` for a hardware-free smoke run,
`--model` for an artifact override, and `--threads` for ONNX Runtime tuning.

To calibrate the webcam, run `python scripts/calibrate_roi.py --source webcam`. Select
the driver box and press Enter on the crop and model input preview to apply it. For CSI
install, headless calibration, and soak commands, see the [Pi deployment guide](docs/DEPLOY_PI.md).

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
| WP5 webcam app | Code done, video smoke and webcam display verification pending |
| WP6 ONNX CPU deployment | Code done, trained-model parity and real measurements pending |
| WP7 Pi app | Code done, Pi hardware verification pending |
| WP8a face-calibrated driver ROI | WP8a code done. V2 extraction and training pending |
| Remaining WP8 improvements and WP9 final integration | Pending |

## ONNX CPU deployment

Run export and optional quantization from `models/eating/` in the training environment after
training. The Pi runtime uses the CPU execution provider and needs only the component's
runtime dependencies and its `pi` extra. See the [runtime decision in PLAN.md](docs/PLAN.md#runtime-onnx-runtime-cpu-ep).

```powershell
python scripts/export_model.py --checkpoint runs/mnv3_baseline/best.pt --out artifacts/eating.onnx
python scripts/quantize_model.py --model artifacts/eating.onnx --out artifacts/eating_int8.onnx --data-root 'D:\rtdms-data\eating\v1'
python scripts/benchmark.py --model artifacts/eating.onnx
python scripts/benchmark.py --model artifacts/eating_int8.onnx --out-dir artifacts/benchmark_int8
```

Export uses opset 17 and batch one by default. Use `--dynamic-batch` for variable batch sizes, or
repeat `--crop` to verify against real 224×224 grayscale crops. Export checks the ONNX graph and
requires maximum absolute logit error at most `1e-4` and identical argmax on every parity sample.
Keep the same-stem JSON sidecar beside the model. The graph outputs logits and the predictor
applies softmax.

Quantization uses static QDQ with signed INT8 activations and per-channel signed INT8 weights.
Calibration uses up to 300 class-stratified crops from `frames_train.csv` with seed 42. Only
train rows are allowed. The calibration method defaults to MinMax and `--method` also accepts
Entropy and Percentile. The comparison uses `frames_val.csv` by default. Use `--manifest` for
another labelled evaluation manifest and `--limit` for a quick run. Review `quant_report.json`
and `quant_report.md` alongside the target-host benchmarks before selecting the INT8 model.

Benchmark reports are written beside the model by default. They identify the host and record
model latency at one through four threads, preprocessing and end-to-end FPS, process RSS and
model size. Use separate output directories to retain FP32 and INT8 results. Run on the Pi
itself for Pi results. Any non-zero throttle mask invalidates the run.
