# Fair evaluation for the Task 6 report: how to re-run it

Everything here is read-only on existing code, models and data. Per-frame model outputs are cached
under `D:/rtdms-data/fair_eval/` (not committed); scores go to `out/` (committed).

## Environment

- Windows, Python 3.11.9. Passes and per-alert scoring (`syndd_pass.py`, `crops_pass.py`,
  `heldobj_events.py`, `score_part2.py`, 7 Dec 2026) ran in the venv
  `C:\Users\youss\venvs\rtdms-train` (ultralytics 8.4.178, torch 2.14.1+cu130, onnxruntime
  1.31.0, mediapipe 1.1.1, opencv 5.0.0, ncnn). That venv was deleted before the last steps;
  `part2_images.py`, `bench.py` and `make_results.py` (13 Dec 2026) ran in
  `C:\Users\youss\rtdms-scratch\lean` (numpy 2.4.6, PyYAML, opencv 5.0.0, ncnn), which is
  enough for them: they read the cached outputs, and the bench calls NCNN / OpenCV DNN directly.
- Added 13 Dec 2026 (face, heart rate, models/eating, confusion matrices): venv
  `C:\Users\youss\venvs\fair-eval` (Python 3.11.9; mediapipe 1.4.0, opencv-python 5.1.0,
  scikit-learn, pandas, mne, neurokit2, matplotlib, onnxruntime). `eating_pkg_eval.py` also runs
  in the lean venv.
- Data downloaded 13 Dec 2026 (not committed): CEW 100x100 faces (official page's Google Drive
  link) -> `D:/rtdms-data/cew`; MPD-DF PSG .edf + annotations (figshare 28455737) ->
  `D:/rtdms-data/mpddf`; BIDMC CSVs (PhysioNet) -> `D:/rtdms-data/bidmc`. The models/eating
  source is extracted read-only from branch `phone/eating-mnv3` to
  `D:/rtdms-data/fair_eval/eating_src`:
  `git archive phone/eating-mnv3 models/eating/src | tar -x -C D:/rtdms-data/fair_eval/eating_src`.
- GPU: RTX 4060 Laptop (YOLO models in the frame pass); everything else on the CPU.
- Code: this branch (`docs/task6-fair-eval`, from `origin/main` 5a26506). Gitignored weights read
  from the main checkout `C:\Users\youss\projects\RTDMS\models\distraction\models` (stock
  `yolo26n.pt`, `yolo26n_coco_416_ncnn_model`). IR-4 and the eating GRU read from the
  `RTDMS-held-object` worktree (branch `overnight/held-object`, 9bca553), where their weights and
  per-frame inputs live.

## Commands (in this folder)

```powershell
$py = "C:\Users\youss\venvs\rtdms-train\Scripts\python.exe"   # any venv with the packages above
```

```powershell
& $py syndd_pass.py 8        # SynDD val + test videos, 10 fps, every image model on the same frames (~35 min, 8 workers)
```

```powershell
& $py crops_pass.py          # Action v2 INT8 NCNN on the saved crops: SynDD val/test, 3MDAD test, DAD
```

```powershell
& $py heldobj_events.py      # IR-4 drinking + eating GRU events with the held-object code
```

```powershell
& $py score_part2.py         # Part 2A per-alert tables -> out/part2_alerts.json
```

```powershell
& $py part2_images.py        # Part 2B per-image table -> out/part2_images.json
```

```powershell
& $py bench.py               # PC latency per frame / crop -> out/bench.json
```

```powershell
$fe = "C:\Users\youss\venvs\fair-eval\Scripts\python.exe"
```

```powershell
& $fe face_eval.py           # Part 1: CEW, MediaPipe + EAR / eyeBlink / Haar, before and after -> out/face.json
```

```powershell
& $fe bidmc_eval.py          # Part 3: heart-rate error of the Pi pipeline on every BIDMC record -> out/bidmc.json
```

```powershell
& $fe physio_eval.py         # Part 3: MPD-DF drowsiness, LODO, every row -> out/physio.json (builds the windows first)
```

```powershell
& $fe eating_pkg_eval.py     # models/eating v2 / v3 / v6 on the same 276 SynDD clips + 3x3 frame confusion -> out/eating_pkg.json
```

```powershell
& $fe confusion.py           # every confusion matrix as a figure + the Action v2 7x7 -> figures/, out/action_confusion.json
```

```powershell
& $fe make_results.py        # results.md + results.json from out/*.json
```

## Files

| File | What it does |
|---|---|
| `common.py` | Paths, the frozen clip lists, the one counting rule and the metrics |
| `syndd_pass.py` | Frame pass: face mesh, det_v2d, det_v2h, stock COCO YOLO26n, State Farm ONNX, live Action v2 hybrid, live held_food3 |
| `crops_pass.py` | Action v2 classifier + ear / lap phone checks on the 2.5 fps crops (the only frames left for 3MDAD and DAD) |
| `heldobj_events.py` | IR-4 and eating GRU alert events, regenerated with the code that produced the Task 6 numbers |
| `score_part2.py` | Every model to alert intervals, thresholds from validation, the per-alert tables |
| `part2_images.py` | The one frozen per-image set and its table |
| `bench.py` | Single-image CPU latency (NCNN 4 threads, OpenCV DNN) |
| `face_eval.py` | Part 1: CEW split (same sizes as Task 6), MediaPipe + EAR / eyeBlink, Haar, before and after threshold tuning |
| `bidmc_eval.py` | Part 3: replays every BIDMC record through the Pi physiology service, HR error vs ECG |
| `physio_eval.py` | Part 3: MPD-DF windows (repo's mpddf_pilot), LODO rows: WESAD model, time, HR, HR + time, HRV LR, random forest |
| `eating_pkg_eval.py` | models/eating v2 / v3 / v6: saved test outputs through its own timing filter, scored with `common.score` |
| `confusion.py` | Confusion-matrix figures (`figures/`) and the Action v2 7-class confusion |
| `md_to_docx.py` | `results.md` -> `results.docx` (Word copy for the supervisor) |
| `make_results.py` | Writes `results.md` (per model: dataset, training, before vs after, result) and `results.json` |
| `out/` | `part2_alerts.json`, `part2_images.json`, `bench.json`, `face.json`, `bidmc.json`, `physio.json`, `eating_pkg.json`, `action_confusion.json`: every measured number |
| `figures/` | Confusion-matrix PNGs |

Then `& $fe md_to_docx.py` for the Word copy. Note: Windows App Control blocks scikit-learn's
histogram-GBM DLL; `physio_eval.py` stubs that module (the random forest does not use it).

## The Task 6 v3 report (Word + PDF)

`make_report.py` builds `report/Task 6 - Model Choice, Training and Evaluation (v3).docx` from `results.json`,
in the same layout as the Task 6 v2 report (its .docx is the template; path at the top of the script). Then
`report/update_fields.ps1 -Docx <full path to the .docx>` makes Word refresh the Contents page and save the PDF.
