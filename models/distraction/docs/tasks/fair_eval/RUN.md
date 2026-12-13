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
& $py make_results.py        # results.md + results.json from out/*.json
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
| `make_results.py` | Writes `results.md` (per model: dataset, training, before vs after, result) and `results.json` |
| `out/` | `part2_alerts.json`, `part2_images.json`, `bench.json`: every measured number |
