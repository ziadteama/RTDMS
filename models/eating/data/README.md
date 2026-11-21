# Dataset preparation

Run from `models/eating/` with the training environment. `configs/data.yaml` defines the inputs,
frozen split, labels, ROIs and output location. Paths in the YAML resolve from its directory.

```powershell
$python = 'C:\Users\youss\venvs\rtdms-train\Scripts\python.exe'
& $python scripts/prepare_data.py --config configs/data.yaml --dry-run
& $python scripts/prepare_data.py --config configs/data.yaml --drivers syndd_13522 dad_Tester1 --only all
& $python scripts/prepare_data.py --config configs/data.yaml --only all
& $python scripts/contact_sheet.py --config configs/data.yaml --count 48 --seed 42
```

The default output is `D:\rtdms-data\eating\v1`. Use a copied config with a separate `out_root`
for smoke runs if a full dataset already exists. A subset run replaces the aggregate manifests
it generates with that subset. Per-recording caches are reusable by the next full run. Use
`--limit-videos N` to cap the sorted selection after filtering drivers. The example smoke
selection has validation and test drivers, so `frames_train.csv` has only its header.

| Command or output | Contents |
| --- | --- |
| `--dry-run` | Parse both sources, validate the frozen driver split and write segment statistics and the log without decoding |
| `--only segments` | Write `segments.csv` plus statistics and the log |
| `--only train` | Write labelled `frames_train.csv` and `frames_val.csv` plus segments and statistics |
| `--only eval` | Write whole-recording `streams_val.csv` and `streams_test.csv` plus segments and statistics |
| `--only all` | Generate all four frame manifests in one pass through each selected recording |
| `frames/`, `streams/` | 224x224 grayscale JPEGs under split, driver, recording and timestamp in milliseconds |
| `segments.csv` | Source intervals for frame provenance and event scoring, including DAD clips |
| `stats.json`, `stats.md`, `prepare.log` | Counts, durations, imbalance, coverage and input or extraction issues |
| `contact_sheets/{CLASS}.jpg` | Seeded samples of training crops, captioned with driver IDs |

Manifests store JPEG paths relative to `out_root` and absolute source recording paths.
The pipeline flushes each per-recording `_frames.csv` to disk before publishing its
`_done.json` marker, so a rerun can rebuild the aggregate manifests after an interruption.
Use a fresh output root when modifying the pipeline itself or when rebuilding a manually edited
cache. The manifests define the dataset. Earlier crops can remain on disk after a settings or
scope change. Run one preparation command per output root at a time.

## Source timing and labels

- SynDD uses the rear-view MP4 and its native constant frame rate as reported by OpenCV.
  The CSV's `Filename` and view carry forward on blank cells. The final numeric suffix is
  the recording block, independently of the `Appearance Block` value. The parser matches
  `Rear_view` and `Rearview` names and uses synchronized dashboard times for a block when
  rear annotations are absent. It reports unmatched rows and invalid intervals.
  If decoding ends before the metadata frame count, the pipeline keeps the extracted rows
  and reports the missing duration and distinct dropped timestamps under `truncated_tail`.
  A shortfall beyond `eof_tolerance_s` (default 2.0 seconds) also counts as a failure and
  is retried on the next run. For decoded recordings, `segments.csv` clips events at
  the available duration. Events entirely beyond EOF are omitted and reported alongside
  clipped events under "Annotations extending beyond media".
- DAD uses `Tester*/<class>/front_IR/img_<index>.png`. The PNG folders have no observed clip
  FPS metadata. The configurable 45 fps default comes from the distraction component's
  dataset inventory. Media time is the numeric image index divided by 45. Missing indices
  are reported and unavailable samples are omitted while the original timeline is preserved.
  The class folder supplies the label for the full clip. DAD is test-only and uses a
  letterboxed full-frame crop.
- Sampling uses a grid anchored at recording time zero and picks the native frame at or
  immediately after each tick. `t_s` is the selected native timestamp. Training uses 5 Hz
  and keeps samples in `[start + 0.5, end - 0.5)`. Validation frames use 10 Hz within labelled
  intervals. Validation and test streams use 10 Hz across the full recording. If valid
  labels overlap, the shortest covering interval wins with ties broken by start time and
  segment ID. `segments.csv` retains those intervals for review and scoring.
- Stream rows outside a retained labelled interval are `UNLABELLED`, including gaps and
  time covered only by skipped classes. Downstream false-alarm scoring can count these rows
  as NORMAL time. Frame and stream seconds by class estimate coverage as sample count divided
  by the requested rate. Total stream hours use each successful recording's timeline length,
  including any reported DAD index gaps.
- SynDD is marked `mono_daylight` and DAD is marked `ir`. Source datasets and generated
  crops live outside Git.

## Face-calibrated SynDD crops (v2)

The baseline's static crop reduces a roughly 1080 px region to 224 px, leaving the face
about 45 px tall and a cup about 20 px across. V2 tests whether a tighter crop preserves
enough mouth, hand and cup detail to improve event recall at the same false-alarm rate.
A fixed box per SynDD recording emulates a fixed installation on the Pi.

```powershell
& $python scripts/prepare_data.py --config configs/data_v2.yaml --only all
& $python scripts/roi_sheet.py --config configs/data_v2.yaml --count 12 --seed 42
```

V2 writes to `D:\rtdms-data\eating\v2`. The pipeline visits each SynDD recording in
frame order and retrieves up to 40 evenly spaced frames for calibration. The same box
applies to every extracted frame and stream sample for that recording. The box and
effective ROI settings are part of each extraction done-marker fingerprint. Static
fallbacks use the original SynDD box and margin. DAD uses its full-frame crop.

`roi_calibration.csv` has one row per SynDD extraction job, including cached jobs. The
`box` column is the normalized box used for extraction, and `crop_side_px` is the
effective square side in pixels after frame clamping (the shorter dimension if
clamping leaves a rectangular crop). Pixel fields are blank when calibration
has no corresponding measurement. `stats.md` and `stats.json` report the fallback count and the
minimum, median and maximum crop side for each group. The seeded `roi_sheet.jpg` uses
those reported ROIs and shows three sampled frames per selected video, with face
detections in yellow, the effective crop outline in green and the 224 px crops alongside.

The default `mediapipe` backend uses the repository's FaceLandmarker model at
`syndd.face_roi.model_path`. Paths are relative to the YAML file. To use Haar, set
`syndd.face_roi.backend: haar` and point `syndd.face_roi.cascade_path` to a local
cascade XML. See the [ROI v2 architecture](../docs/ARCHITECTURE.md#face-calibrated-roi-v2)
for the crop geometry, fallback rules and equivalent Pi command.
