# models/eating — plan and architecture decisions (orchestrator: Claude Code, worker: Codex)

Started 2026-11-21 on branch `phone/eating-mnv3`. Goal: NORMAL / EATING / DRINKING / UNCERTAIN for
a driver seen by a **center-mirror NIR camera (~160° FOV)**, **Raspberry Pi 5 CPU only** (no Hailo,
no GPU, no cloud). This is a new, self-contained component; it does **not** modify
`models/distraction/` (whose `held_v1` / `held_food3` path is the baseline to beat).

## 1. Evidence used for the decisions

| Fact | Source |
|---|---|
| SynDD A1 rear-view video = center-mirror view, monochrome (colour 0.1), 69 drivers, 30 fps 1920×1080, time-stamped segments incl. drinking (Class 1) and eating (Class 4) | `models/distraction/action_v1/dataset_inventory.md`; `D:\rtdms-data\public\syndd\A1\user_id_*/user_id_*.csv` |
| Frozen driver-disjoint IR split: train 49 / val 10 / test 10 SynDD drivers + 3 DAD drivers (test) | `models/distraction/action_v1/ir_split.json` |
| Current product on IR test: drinking 16/18 SynDD + 2/2 DAD; eating 13/19 at 10.15 FA/h (SynDD) | `models/distraction/action_v1/ir_report.md` §2 |
| DAD front_IR (true IR, 3 drivers, drinking only, clip folders) | `D:\rtdms-data\raw\dad\x\DAD\Tester{1,10,11}` |
| EBDD: RGB side view, 13 drivers, eating with visible food | `D:\rtdms-data\raw\ebdd\x\EBDD_Video_Database` |
| Drive&Act inner-mirror NIR videos on disk (15 drivers), **annotations missing** | `D:\Data Sets\inner_mirror\vp*` |
| Training env: `C:\Users\youss\venvs\rtdms-train` — Py 3.11.9, torch 2.14.1+cu130 (CUDA OK, RTX 4060 8 GB), torchvision 0.29.1, onnx 1.23, onnxruntime 1.31, opencv 5.0, pytest, ruff | measured 2026-11-21 |
| Windows Application Control blocks some native binaries (ncnn2table.exe always) | project memory |

## 2. Datasets — selected, and blocked

| Dataset | Role | Status |
|---|---|---|
| **SynDD A1 rear view** | primary train / val / test (mirror view, monochrome) | on disk, labels on disk |
| **DAD front_IR** (3 drivers) | true-IR drinking **test only** | on disk |
| EBDD (RGB) | optional extra eating positives (gray-converted, flagged `modality=rgb2gray`, never in IR test) | on disk; WP8 only if eating recall is the failure |
| Drive&Act inner_mirror (NIR) | best viewpoint match; has eating, drinking, opening/closing bottle, fetching object = ideal hard negatives | **BLOCKED: user must register at driveandact.com and download the activity annotation CSVs** |
| DMD (IR face/body cams) | extra IR drinking | **BLOCKED: request access at dmd.vicomtech.org** |
| 100-Driver (NIR, eating + drinking) | extra NIR eating | **BLOCKED: request form at 100-driver.github.io** |
| State Farm (RGB, Kaggle) | not used: RGB, side view, no eating class | not on disk; low value for this viewpoint |

Grayscale-converted RGB is **not** treated as IR. Results on SynDD (monochrome daylight, not
active IR) are not proof of performance on the final camera: that needs recordings from it.

### Label mapping (SynDD `Label (Primary)`)
- `Class 1` drinking → **DRINKING**; `Class 4` eating → **EATING**
- `Class 0,2,3,5,6,7,8,11,12,13,14,15` → **NORMAL** (negatives: normal, phone call L/R, text L/R,
  reaching behind, control panel, talk to passenger ×2, yawning, hand on head, singing)
- `Class 9,10` (pick up from floor) → **skipped** (configurable)
- Unlabelled time between segments → not used for frame training; used as NORMAL time for
  false-alarm scoring.
- Known gaps (no labels in any on-disk IR set): *holding a bottle/food without consuming*,
  *adjusting glasses*. Covered later only by Drive&Act or our own camera recordings.

## 3. Architecture (simplest viable first)

```
frame (gray/NIR) → [optional undistort] → driver ROI crop (config, LHD/RHD mirror) → 224×224
  → MobileNetV3-Small (3 classes, ImageNet init) → softmax probs
  → TemporalFilter (timestamp-based EMA + state machine + hysteresis + min duration)
  → state ∈ {NORMAL, EATING, DRINKING, UNCERTAIN} + confidence
```

- **Model:** torchvision `mobilenet_v3_small`, ImageNet weights, classifier → 3 classes. Gray
  replicated to 3 channels, ImageNet mean/std. 224×224.
- **ROI:** a normalized `[x0,y0,x1,y1]` driver box per camera/dataset in config, expanded by a margin
  and squared before resize so hands/cups near the mouth are not cut; `rhd: true` mirrors the box.
  A `full` mode (whole frame letterboxed) exists for the ablation "does driver cropping help?".
- **UNCERTAIN** is not a trained class: it comes from low max-probability, too little recent
  evidence (stale/no frames), or a bad-input flag (frame too dark/flat).
- **Temporal model (GRU on MobileNetV3 features)** is **WP8, conditional**: only if the event-level
  evaluation shows holding-vs-consuming / gesture confusion the filter cannot fix; kept only if it
  beats the baseline on the same held-out data.

### Runtime: ONNX Runtime (CPU EP)
- Official aarch64 wheels (`pip install onnxruntime`), no build step; MobileNetV3 ops (hardswish,
  SE) fully supported; static INT8 QDQ quantization via `onnxruntime.quantization` with a
  calibration set, runnable on this PC. NCNN rejected: its INT8 tool is blocked on this PC and the
  extra conversion adds risk. TFLite rejected: needs an ONNX→TF conversion step with no gain here.
- PyTorch never runs on the Pi path.

### Divergence from repo invariants (recorded on purpose)
- "Models report, fusion decides": the TemporalFilter emits an activity **state**, not a buzzer
  decision. Alert patterns stay in `fusion/`. The state is the component's output, like the
  existing `held_live` rule.

## 4. Metrics (all on held-out drivers; test scored once at the end)
- Frame level (val/test, labelled segments only): accuracy, macro-F1, per-class P/R, confusion matrix.
- Event level (whole untrimmed rear-view videos, frames sampled at 10/s, filter applied): event
  recall per class (an event is caught if the right-class state overlaps the segment), event
  precision, false alarms per hour over all non-target time, detection delay from segment start.
- Same protocol on DAD front_IR drinking.
- Comparison row: `held_food3` product from `ir_report.md` (note any protocol differences).
- Performance: model-only ms/frame (FP32 vs INT8, 1/2/4 threads), pipeline FPS, RSS, model size —
  laptop numbers labelled as laptop; Pi numbers only when measured on the Pi.

## 5. Work packages (Codex implements; Claude reviews and re-runs the gates)

| WP | What | Gate |
|---|---|---|
| WP1 | scaffold `models/eating/` (pyproject, configs, logging, preprocessing + ROI, tests) | pytest + ruff green, re-run by Claude |
| WP2 | SynDD/DAD importer → frame cache + manifest (provenance), split from `ir_split.json`, stats | stats file reviewed; ROI contact sheet reviewed |
| WP3 | MobileNetV3-Small training + evaluation (GPU, AMP, early stop, checkpoints, curves, CM) | real val metrics; Claude re-runs eval |
| WP4 | TemporalFilter (timestamp-based) + event-level scorer | unit tests on synthetic sequences |
| WP5 | Windows webcam app | runs on webcam, real inference |
| WP6 | ONNX export, parity, INT8, benchmark | parity test + measured numbers |
| WP7 | Picamera2 app (latest-frame, headless, logging) | runs on Pi when reachable |
| WP8 | targeted fixes from real failures (ROI, EBDD, GRU) | must beat WP3/WP4 baseline on val |
| WP8b | frozen MobileNet features, GRU head, and paced video replay | Code done. Retention requires a win on the same validation events |
| WP9 | final integration, docs, test scored once | full gate |
