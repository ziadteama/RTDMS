# Eating component architecture

See [PLAN.md](PLAN.md) for the architecture decisions and work-package gates.

## Configuration and logging

The three YAML loaders return frozen dataclasses. Path fields resolve from the YAML file's
directory and may refer to future artifacts. Unknown keys, missing required keys and
invalid values raise `ConfigError`. Missing or disabled calibration yields no remapper.
When enabled, the calibration must match the frame resolution and supply the OpenCV
pinhole or fisheye intrinsics and distortion coefficients. Camera ROI mode provides the
capture-side default. Live inference applies `inference.yaml`'s `roi_mode` to
that geometry for the full-frame ablation.

`setup_logging` configures the package logger with a console handler and an optional
rotating file handler. The log file's parent directory must exist.

## Frame flow

```text
camera -> uint8 grayscale -> optional calibrated remap -> driver crop -> resize -> float32 CHW
                        -> sampled brightness/contrast check (when requested)
```

Frames carry a zero-based index and a high-resolution host capture timestamp in seconds from
`time.perf_counter()`. Live cameras implement the latest-frame contract. Video replay decodes
on demand. The live apps return the latest frame due on the video timeline, falling back to
the file's nominal FPS when the decoder cannot report timestamps. Synthetic capture generates
on demand up to the configured camera FPS and returns no frame between capture times, allowing the live loop
to sleep while it waits. The video timeline is a separate concern for event scoring.

Static boxes use normalized coordinates on the original frame dimensions. When calibration
is enabled, configure the ROI against the rectified view at those same dimensions. Coordinates
are mirrored for right-hand drive, expanded by margin and optionally squared by growing the
short side. The resulting half-open pixel box shifts inside the frame before any axis that
exceeds the image size is constrained. Full-frame mode uses black padding to preserve aspect
ratio. Downstream callers share the same transform and normalization.

## Failure policy

An idle or exhausted source returns `None`. An unopenable video raises `OSError`; a video
decode failure ends the stream and releases capture. Invalid frame layouts and mismatched
calibration sizes raise `ValueError`. Low brightness or contrast returns a failed quality
flag. The temporal filter treats failed quality checks and missing probabilities as
missing evidence.

## Baseline classifier training

WP2 frame manifests point to 224x224 grayscale JPEG crops. The training dataset applies
configurable affine and photometric perturbations to the crop, then uses the shared ImageNet
normalization to produce three channels. IR simulation combines a darkening gamma curve,
vignetting and noise as a crude approximation of darker sensor imagery. SynDD EATING labels
can include frames with no visible food or hand-to-mouth motion. DAD true IR is held out for
testing and has a different brightness distribution.

MobileNetV3-Small uses ImageNet initialization and three logits in NORMAL, EATING, DRINKING
order. Training defaults to inverse-frequency sampling with replacement, AdamW and per-step
linear warmup followed by cosine decay. CUDA uses fp16 AMP. Validation uses labelled held-out
driver frames with unweighted cross-entropy and selects the checkpoint by macro-F1 across the
three classes. Absent classes contribute zero F1, and the metrics record undefined precision
or recall. Training and evaluation use PyTorch in their own entry points.

Run the training and evaluation commands in the [component README](../README.md).
Labelled evaluation writes overall and per-class scores, a confusion matrix, and accuracy
by driver and modality. The stream exporter preserves all timestamps, source fields and labels
with three probability columns per frame for event scoring.

## Temporal activity state

MobileNetV3-Small has three trained classes: NORMAL, EATING and DRINKING. Only
`TemporalFilter` produces UNCERTAIN. The filter uses timestamp differences between valid
samples for the EMA. The first valid sample initializes it. A zero time constant uses
the current sample directly.

An activity must lead the smoothed probabilities and meet its enter threshold throughout
the entry dwell. The active class returns to NORMAL after its probability stays below
its lower exit threshold for the exit dwell. While an activity is active, the other
activity can satisfy the switch dwell for a direct switch. If both timers mature at the
same sample, the direct switch takes priority. Missing or stale evidence interrupts
pending dwell timers. Warm-up, stale input, and low top probability can mask the output as
UNCERTAIN while preserving the activity state. A gap beyond the reset limit clears the EMA,
activity state and warm-up progress. Every output-state change emits a timestamped
transition with its confidence.

## Frozen-feature temporal model

The frame cache stores one 576-dimensional pooled MobileNet vector and the three frame
logits per manifest row. Training and validation group labelled frames by split, driver,
video and segment. Both use windows at 0.4 s strides. The default window has 16 samples at
0.2 s intervals, with 3.0 s between its first and last timestamps. Nearest-time sampling
rejects any target farther than half a step from an available frame. Validation window
macro-F1 selects the head checkpoint. Training applies inverse-frequency sampling, time
offset and stretch, Gaussian feature noise and feature dropout.

Stream scoring and live inference end each window at the current frame timestamp.
The 128-unit GRU uses input LayerNorm and a linear classifier on the last hidden state.
Incomplete windows provide missing evidence, including in mean fusion. Live inference
uses one MobileNet ONNX pass and keeps a time-bounded feature history for the GRU ONNX
head. The two exports identify the same frame checkpoint in their sidecars.

| Work package | Status |
| --- | --- |
| WP8b temporal pipeline and replay pacing | Code done, test execution and matched validation event sweep pending |

## Frozen product inference

`configs/inference.yaml` selects the FP32 v2 frame ONNX with pooled features
from `runs/mnv3_v2/best.pt` and the OOF GRU ONNX from `runs/gru_v2_oof/best.pt`.
The exports are `artifacts/eating_v2.onnx` and `artifacts/eating_gru_v2.onnx`.
`temporal` fusion uses GRU probabilities. The static ROI uses the box saved
by face calibration in `configs/camera.yaml`.

DRINKING is enabled with entry 0.6, exit 0.35, and an EMA time constant of 0.3 s.
Minimum on, off, and switch dwell times are 0.4, 0.8, and 0.8 s. Evidence becomes
stale after 0.5 s and resets after 2.0 s. Warmup is 0.3 s and the UNCERTAIN
probability threshold is 0.45.

EATING exceeded the validation false-alarm budget and is disabled pending real
eating data. The overlay displays `EATING: disabled (not validated)`.
[Measured evidence](EVIDENCE.md)

Omitting `temporal.enabled_activities` enables both activities for compatibility
with earlier configs. The EMA retains all three class probabilities and its raw
maximum controls the UNCERTAIN gate. For the top-class comparison, the filter
adds disabled activity mass to NORMAL and excludes disabled classes. A NORMAL
output reports the combined probability as its confidence.

## Event scoring

Scoring uses `temporal.enabled_activities` from the inference config. Disabled
activities retain their ground-truth event counts and are marked disabled. They
produce no predicted intervals and have no recall or FA/h score. For each class,
its annotated time still subtracts from its own FA denominator and remains
non-target time for the other class.

Replay starts a new filter for every driver/video pair, including each separate DAD
clip. The scorer uses only videos present in the selected split's probability dump.
Stream duration runs from first to last sample. Between samples, replay holds the last
output until the next update. A state interval ends at the next state change or the final
sample timestamp. The UNCERTAIN fraction is the sum of seconds in that output divided by
stream duration.

- **Recall** is the fraction of class events overlapped by a same-class prediction
  during the annotation or the trailing grace period. Wrong-class counts missed events
  overlapped by the other activity in that same window.
- **Detection delay** is the earliest overlapping same-class interval's onset minus
  the annotation start, reported as the median and 90th percentile of caught events.
  An interval already active before the annotation can yield a negative delay.
- **Precision** is the fraction of same-class predictions overlapping any class
  annotation extended by grace on both sides. Endpoints count as overlaps for matching.
- **False alarms per hour** counts predictions with no such match and divides by stream
  hours outside the union of that class's original annotated intervals, clipped to
  stream bounds. Other activities and unlabelled time count toward that denominator.
- **False-alarm attribution** uses the original source label with the most annotated
  time overlapping the false interval. Labels tied on positive duration are ordered
  alphabetically. An interval with no positive-duration overlap is attributed to UNLABELLED.

Metrics use the same definitions for the pooled result and the driver/source breakdowns.
Undefined ratios and delays appear as null in JSON and a dash in Markdown.
See the [component README](../README.md#event-scoring) for the scoring and sweep commands.

## ONNX CPU deployment

ONNX Runtime's CPU execution provider supports the MobileNetV3 graph and ships a 64-bit
ARM wheel for the Pi. See [PLAN.md](PLAN.md#runtime-onnx-runtime-cpu-ep) for the deployment
decision. The legacy TorchScript exporter emits opset 17 directly. PyTorch is used for export
and its parity check. The graph takes float32 NCHW input and produces logits. Export publishes
the model after ONNX checker validation and parity within `1e-4` maximum absolute logit error
with identical argmax on every input.

Live apps can construct `OnnxPredictor.from_config` and pass the float32 CHW output of
`preprocess`. The predictor checks the sidecar's class order and input signature and applies
softmax before returning probabilities and ONNX Runtime call time. The sequential CPU session
defaults to three intra-op threads in `inference.yaml` to leave capacity for capture and other
models. Batch-one exports process larger requested batches one frame at a time.

For optional static INT8, ONNX Runtime runs shape inference and optimization before QDQ
quantization. Calibration draws a fixed-seed, class-stratified sample of training crops with
the same normalization used by the runtime. The held-out comparison reports accuracy,
macro-F1, per-class recall, argmax agreement and mean absolute probability change. See the
[deployment commands](../README.md#onnx-cpu-deployment).

| WP6 gate | Status |
| --- | --- |
| Export, predictor, quantization, benchmark and synthetic tests | Code done, test execution pending |
| Trained checkpoint parity and held-out INT8 accuracy | Pending training and evaluation |
| Host and Raspberry Pi 5 latency and memory | Pending measurement |

## Live applications

`run_webcam.py` and `run_pi.py` use the same acquisition and inference loop. A capture
worker for each live adapter overwrites one lock-protected slot. Each read consumes its
contents. Webcam capture retries after consecutive failures with bounded backoff.
Picamera2 uses three YUV420 buffers, disables its completed-frame queue and releases
every request after extracting the luma view. The luma slice needs no grayscale conversion.
Video and synthetic sources use the same loop with pull-based acquisition.

The loop checks quality on grayscale after optional undistortion, then uses shared
preprocessing and the CPU predictor on passing frames. Stalled capture feeds missing
evidence to the filter at most every 100 ms once input goes stale. Captures older than an
idle update are skipped to preserve monotonic filter timestamps.

The overlay and headless status use measured frame and inference FPS, model time, and
pipeline latency. JSONL transitions include UTC wall-clock and performance-counter timestamps. Periodic
status includes bounded-window percentiles, RSS when available, frame index gaps, and
polls without fresh frames. Host latency ends at the filter output and uses the same
performance counter as capture, FPS and stale-input timing. Pi captures can add sensor-to-host
time from libcamera metadata. That duration is computed separately in the CLOCK_BOOTTIME
domain before it is added to the host duration.
See the [Pi deployment guide](DEPLOY_PI.md) for camera setup, ROI calibration and soak testing.

| Work package | Status |
| --- | --- |
| WP5 shared loop and webcam app | Code done, video smoke and webcam display verification pending |
| WP7 Picamera2 app and ROI calibration | Code done, Pi hardware verification pending |

## Face-calibrated ROI v2

The SynDD validation baseline reached 0.558 frame macro-F1. In a 96-point event
filter sweep, the reported DRINKING result was 14/20 events at 3.6 false alarms per
hour, and no EATING setting reached at most 5 false alarms per hour. V2 tests whether
increasing the mouth, hand and cup resolution improves these event results.

Dataset prep and the Pi calibration command call the same `calibrate_face_roi` function.
SynDD samples up to 40 evenly spaced frames per recording. The installed camera samples
40 frames about 100 ms apart by default, using the same rectified grayscale view as
inference. Adjust `search_box` for the driver's expected location. The default is
`[0.30, 0.10, 0.95, 1.00]` in the LHD convention and mirrors for an RHD installation.

1. Cover the search box with square tiles of side `tile_px` (640 pixels by default,
   capped at the shorter frame dimension) and at least 35% overlap along each axis.
   Run MediaPipe Tasks FaceLandmarker in IMAGE mode on each tile at native resolution,
   converted to three-channel SRGB. Map the landmark bounding boxes back to frame
   coordinates and keep the larger box when intersection over union exceeds 0.3.
2. Keep the largest detection by area whose centre lies in the search box on each
   frame. Use the median centre, width and height across these detections.
3. Start with a square of side `2.8 × median face height` centered horizontally on
   the median face centre. Its top starts 0.6 face heights above the median face top,
   leaving 1.2 face heights below the chin before frame fitting. Cap the side at
   the shorter frame dimension and shift the square inside the frame. Store
   normalized coordinates. At extraction and inference, `compute_roi`
   uses zero additional margin and its existing outward pixel rounding, squaring and
   frame fitting before resizing to 224 × 224.
4. Reject calibration below 8 detections, if the frame dimensions change during
   calibration, or if the interquartile range of any of centre x, centre y, width or
   height exceeds 0.5 times the median face height. Dataset prep uses its configured
   static crop on rejection. The camera previews its current crop and skips the
   config write. A missing or invalid detector asset is a setup error.

With the camera installed, have the driver sit normally during capture. Use the
same backend as dataset prep. The default `mediapipe` backend uses the repository's
FaceLandmarker asset at `roi.face_calibration.model_path`. For Haar, set
`roi.face_calibration.backend: haar` and supply an existing local XML via
`roi.face_calibration.cascade_path`. Both paths resolve relative to the YAML file.
This headless command saves the
preview and writes the calibrated box with zero margin, square enabled and a YAML backup
when calibration succeeds. Inference uses the saved box in static ROI mode.

```sh
python scripts/calibrate_roi.py --auto-face --headless --preview roi-preview.jpg --write
```
