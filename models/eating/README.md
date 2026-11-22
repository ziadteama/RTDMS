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

Video replay follows wall time and skips past frames when inference falls behind. Replay
ends at EOF. Pass `--no-realtime` to process every frame as fast as inference permits.
Press `q` or Esc to stop a live display. Both applications accept `--source synthetic`
for a hardware-free smoke run, `--model` for an artifact override, and `--threads`
for ONNX Runtime tuning.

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
Ground-truth events for disabled activities are counted and marked disabled.
`--grace-s` defaults to 2 seconds. See the [event metric definitions](docs/ARCHITECTURE.md#event-scoring).

To repeat the two-activity research sweep on validation data, copy the config and set
`temporal.enabled_activities` to `[EATING, DRINKING]` in the copy. Pass that copy via
`--config` and append
`--sweep '{enter_EATING: [0.55, 0.6], enter_DRINKING: [0.55, 0.6], min_on_s: [0.4, 0.6], ema_tau_s: [0.2, 0.4]}'`
or pass a YAML file with that mapping. Omitted grid keys use the inference config.
`sweep.csv` contains the Cartesian product and metrics. `best_params.json` records the best
full filter setting separately for each class, maximizing recall within `--fa-budget`
(default 5 FA/h), with ties going to the lower FA/h. Each class's selected setting can differ.

| Work package | Status |
| --- | --- |
| WP1 scaffold, preprocessing and camera interfaces | Done |
| WP2 dataset preparation | V1 and v2 extraction measured |
| WP3 training and evaluation | V2 selected on validation |
| WP4 temporal filter and event scoring | Frozen validation-tuned settings |
| WP5 webcam app | Laptop v1 replay measured |
| WP6 ONNX CPU deployment | V2 frame FP32 parity verified and FP32 selected |
| WP7 Pi app | Pi 5 benchmark and soak pending |
| WP8 face-calibrated ROI and temporal GRU | V2 frame model and out-of-fold GRU selected |
| WP9a product configuration | Frozen for DRINKING. EATING disabled pending real eating data. GRU export and one-time test scoring pending. [Evidence](docs/EVIDENCE.md) |
| WP10a EatSense and source-class sampling | Implemented. Real-data extraction, training and event validation pending. |
| WP10b EBDD real-food evaluation | Importer and whole-video scorer implemented. Extraction and model evaluation pending. |

## WP10a EatSense

From `models/eating`, extract the archives after the downloads finish. Skip extraction for
directories already populated. V3 prepares EatSense crops only, then merges their manifests
with the existing v2 SynDD and DAD manifests. See [EatSense data notes](data/README.md#wp10a-eatsense).

```powershell
$python = 'C:\Users\youss\venvs\rtdms-train\Scripts\python.exe'
$raw = 'D:\rtdms-data\raw\eatsense'
$eating = 'D:\rtdms-data\eating'
New-Item -ItemType Directory -Force -Path "$raw\x_labels", "$raw\x_videos", "$raw\x_testset" | Out-Null
tar -xf "$raw\True2D3D.zip" -C "$raw\x_labels"
tar -xf "$raw\deepfaked.zip" -C "$raw\x_videos"
tar -xf "$raw\testset.zip" -C "$raw\x_testset"

& $python -m pytest -q
$video = Get-ChildItem "$raw\x_videos" -Recurse -Filter '*_anonymized.mp4' -File | Select-Object -First 1
& $python -c 'import cv2, sys; cap = cv2.VideoCapture(sys.argv[1]); assert cap.isOpened(); fps = cap.get(cv2.CAP_PROP_FPS); assert fps > 0; print(sys.argv[1], fps); cap.release()' $video.FullName
& $python scripts/prepare_data.py --config configs/data_v3.yaml --only all
& $python scripts/merge_manifests.py --inputs "$eating\v2" "$eating\v3" --out-root "$eating\v3_merged"
& $python scripts/train.py --config configs/train_v3.yaml --name mnv3_v3
```

Check `stats.json` for extraction failures and `eatsense_split.json` for the reported FPS and
split assignments before training. For validation event scoring, dump the whole stream once
and enable both activities in a local scoring config. Use each source's separate report to
compare false alarms per hour.

```powershell
$merged = "$eating\v3_merged"
$run = 'runs/mnv3_v3'
& $python scripts/evaluate.py --checkpoint "$run/best.pt" --manifest "$merged/streams_val.csv" --dump-probs --out "$run/eval_streams_val"
(Get-Content configs/inference.yaml -Raw).Replace('enabled_activities: [DRINKING]', 'enabled_activities: [EATING, DRINKING]') |
    Set-Content -Encoding ascii "$run/inference_score.yaml"
foreach ($source in 'eatsense', 'syndd') {
    & $python scripts/score_events.py --probs "$run/eval_streams_val/probs.csv" --segments "$merged/segments.csv" --split val --source $source --config "$run/inference_score.yaml" --out "$run/events_val_$source"
}
```

## WP10b EBDD real-food evaluation

Run from `models/eating` in the training environment. EBDD has one label per video.
The test drivers are AKKAS, EHSAN, RIPON and TASHRIF. Seed 42 picks two validation
drivers from the other nine, leaving seven for optional training.

```powershell
$python = 'C:\Users\youss\venvs\rtdms-train\Scripts\python.exe'
$eating = 'D:\rtdms-data\eating'
$ebdd = "$eating\v3_ebdd"
$frame = 'runs/mnv3_v2/best.pt'
$run = 'runs/ebdd_v2'
& $python -m pytest -q tests/test_ebdd.py tests/test_events.py tests/test_merged_manifests.py
& $python scripts/prepare_data.py --config configs/data_ebdd.yaml --only all
& $python scripts/evaluate.py --checkpoint $frame --manifest "$ebdd/streams_val.csv" --dump-probs --out "$run/val_probs"
$grid = '{enter_EATING: [0.5, 0.6, 0.7], min_on_s: [0.2, 0.4, 0.6]}'
& $python scripts/score_ebdd.py --probs "$run/val_probs/probs.csv" --segments "$ebdd/segments.csv" --split val --config configs/inference.yaml --force-enable EATING --sweep $grid --fa-budget 5 --out "$run/val"
```

Check `stats.json` for extraction failures and `roi_calibration.csv` for full-frame
fallbacks. Validation and test streams contain every video from their drivers at 10 fps.
The example dumps frame-model probabilities and replays the configured temporal filter.
`--force-enable EATING` adds EATING to the config's enabled activities for diagnosis.

The scorer reports videos caught, the mean fraction of each eating video spent in the
EATING state, and false alarms per hour of non-eating video. It writes `ebdd_events.json`
and `ebdd_events.md`. Validation selection maximizes whole-video recall within the FA/h
budget and breaks ties with lower FA/h. Use `best_params.json` and `sweep.csv` to freeze
the settings before scoring test. If a row meets the budget, copy the scoring config
under `configs/` and set its `temporal.enter.EATING`, `temporal.min_on_s`, and
`temporal.enabled_activities` to the selected values and activities.

```powershell
$fixedConfig = 'configs/inference_ebdd_selected.yaml'
& $python scripts/evaluate.py --checkpoint $frame --manifest "$ebdd/streams_test.csv" --dump-probs --out "$run/test_probs"
& $python scripts/score_ebdd.py --probs "$run/test_probs/probs.csv" --segments "$ebdd/segments.csv" --split test --config $fixedConfig --out "$run/test"
```

For optional training, set `ebdd.use_for_train: true` in `configs/data_ebdd.yaml` and
rerun preparation. This extracts training-driver frames at 5 fps. Treat whole-video
EATING labels as weak supervision because most frames may contain no food at the mouth.
The default produces empty EBDD frame manifests, and EBDD validation stays stream-only.

```powershell
& $python scripts/merge_manifests.py --inputs "$eating/v2" "$eating/v3" $ebdd --out-root "$eating/v3_merged_ebdd"
(Get-Content configs/train_v3.yaml -Raw).Replace('v3_merged', 'v3_merged_ebdd') |
    Set-Content -Encoding ascii configs/train_v3_ebdd_local.yaml
& $python scripts/train.py --config configs/train_v3_ebdd_local.yaml --name mnv3_v3_ebdd
```

## WP8b temporal validation

Run from `models/eating`. The v2 frame training config changes only the dataset root.
Cache all four manifests with the same v2 frame checkpoint. Each cache contains pooled
float16 features and float32 frame logits from the same forward pass.

```powershell
python scripts/train.py --config configs/train_v2.yaml --name mnv3_v2
$data = 'D:\rtdms-data\eating\v2'
$frame = 'runs/mnv3_v2/best.pt'
$researchConfig = Read-Host 'Path to the research config with both activities enabled'
python scripts/extract_features.py --checkpoint $frame --out runs/features_v2 --manifest "$data/frames_train.csv" --manifest "$data/frames_val.csv" --manifest "$data/streams_val.csv" --manifest "$data/streams_test.csv"
python scripts/train_temporal.py --config configs/temporal.yaml
$head = 'runs/gru_v2/best.pt'
foreach ($mode in 'frame', 'temporal', 'mean') {
    python scripts/temporal_probs.py --features runs/features_v2/streams_val --checkpoint $head --fuse $mode --out "runs/gru_v2/$mode/probs.csv"
    python scripts/score_events.py --probs "runs/gru_v2/$mode/probs.csv" --segments "$data/segments.csv" --split val --config $researchConfig --sweep $grid --fa-budget 5 --out "runs/gru_v2/$mode"
}
```

Set `$grid` to the same sweep grid file or inline YAML used for the baseline. Compare
caught events, false alarms per hour and delays on the same validation events. Temporal
and mean fusion emit empty probabilities until the full window is available. Keep the
temporal model only if it beats frame-only on validation. Leave the test stream unscored
until validation selects the final model and thresholds.

To resume training, pass `--resume runs/gru_v2/last.pt` to `train_temporal.py`.
For deployment, export both models from the checkpoints used in validation.

```powershell
python scripts/export_model.py --checkpoint $frame --out artifacts/eating_v2.onnx --with-features
python scripts/export_temporal.py --checkpoint $head --out artifacts/eating_gru.onnx
```

These WP8b commands reproduce the in-sample experiment. Use a separate research
config with both activities enabled for the validation sweep.

## WP8c driver-fold GRU training

Each training driver gets features and frame logits from a fold model trained with that
driver held out. This avoids training the GRU on overly clean inputs from a frame model
that already saw those crops. Fold models use the original validation split for early
stopping. GRU validation, stream scoring and deployment use the full v2 frame model,
`runs/mnv3_v2/best.pt`. OOF extraction is only for GRU training.

Run from `models/eating` in the training environment. Fold IDs start at zero.

```powershell
$data = 'D:\rtdms-data\eating\v2'
$folds = 'runs/folds_v2'
$frame = 'runs/mnv3_v2/best.pt'
$features = 'runs/features_v2'
$gru = 'runs/gru_v2_oof'

python scripts/make_folds.py --manifest "$data/frames_train.csv" --out $folds --k 3 --seed 42
if ($LASTEXITCODE -ne 0) { throw 'Fold generation failed' }
$foldArgs = @()
foreach ($k in 0..2) {
    $name = "mnv3_v2_fold_$k"
    python scripts/train.py --config configs/train_v2.yaml --name $name --exclude-drivers-file "$folds/fold_$k.txt" --epochs 10
    if ($LASTEXITCODE -ne 0) { throw "Training failed for fold $k" }
    $foldArgs += @('--fold-checkpoint', "$k=runs/$name/best.pt")
}
python scripts/extract_features.py --oof $folds @foldArgs --manifest "$data/frames_train.csv" --out runs/features_v2_oof
if ($LASTEXITCODE -ne 0) { throw 'OOF extraction failed' }

# Reuse the existing full-model caches. Build any missing ones from the full checkpoint.
foreach ($manifest in 'frames_val', 'streams_val', 'streams_test') {
    if (!(Test-Path "$features/$manifest/metadata.json")) {
        python scripts/extract_features.py --checkpoint $frame --out $features --manifest "$data/$manifest.csv"
        if ($LASTEXITCODE -ne 0) { throw "Extraction failed for $manifest" }
    }
}
python scripts/train_temporal.py --config configs/temporal_oof.yaml
if ($LASTEXITCODE -ne 0) { throw 'OOF GRU training failed' }

$grid = Read-Host 'Enter the sweep grid path or inline YAML used for the v2 baseline'
$researchConfig = Read-Host 'Path to the research config with both activities enabled'
foreach ($mode in 'temporal', 'mean') {
    python scripts/temporal_probs.py --features "$features/streams_val" --checkpoint "$gru/best.pt" --fuse $mode --out "$gru/$mode/probs.csv"
    if ($LASTEXITCODE -ne 0) { throw "Probability replay failed for $mode" }
    python scripts/score_events.py --probs "$gru/$mode/probs.csv" --segments "$data/segments.csv" --split val --config $researchConfig --sweep $grid --fa-budget 10 --out "$gru/$mode"
    if ($LASTEXITCODE -ne 0) { throw "Event scoring failed for $mode" }
}
```

Compare the sweep curves with the v2 frame-only baseline on the same validation streams.

## ONNX CPU deployment

The frozen `configs/inference.yaml` uses the FP32 v2 face-calibrated frame ONNX with
features and the out-of-fold GRU in `temporal` fusion mode. It enables only DRINKING.
EATING did not meet the validation false-alarm budget and needs real eating data.
[Evidence](docs/EVIDENCE.md)

Run the exports from `models/eating/` and deploy both ONNX files with their JSON
sidecars. The Pi runtime uses the CPU execution provider and needs only the component's
runtime dependencies and its `pi` extra. See the [runtime decision in PLAN.md](docs/PLAN.md#runtime-onnx-runtime-cpu-ep).

```powershell
python scripts/export_model.py --checkpoint runs/mnv3_v2/best.pt --out artifacts/eating_v2.onnx --with-features
python scripts/export_temporal.py --checkpoint runs/gru_v2_oof/best.pt --out artifacts/eating_gru_v2.onnx
python scripts/benchmark.py --model artifacts/eating_v2.onnx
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
and `quant_report.md` for the experimental INT8 results.

Benchmark reports are written beside the model by default. They identify the host and record
model latency at one through four threads, preprocessing and end-to-end FPS, process RSS and
model size. Use separate output directories to retain FP32 and INT8 results. Run on the Pi
itself for Pi results. Any non-zero throttle mask invalidates the run.
