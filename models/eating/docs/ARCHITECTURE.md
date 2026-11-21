# Eating component architecture

See [PLAN.md](PLAN.md) for the architecture decisions and work-package gates.

## Configuration and logging

The three YAML loaders return frozen dataclasses. Path fields resolve from the YAML file's
directory and may refer to future artifacts. Unknown keys, missing required keys and
invalid values raise `ConfigError`. Missing or disabled calibration yields no remapper.
When enabled, the calibration must match the frame resolution and supply the OpenCV
pinhole or fisheye intrinsics and distortion coefficients. Camera ROI mode provides the
capture-side default. Future inference callers can apply `inference.yaml`'s `roi_mode` to
that geometry for the full-frame ablation.

`setup_logging` configures the package logger with a console handler and an optional
rotating file handler. The log file's parent directory must exist.

## Frame flow

```text
camera -> uint8 grayscale -> optional calibrated remap -> driver crop -> resize -> float32 CHW
                        -> sampled brightness/contrast check (when requested)
```

Frames carry a zero-based index and a monotonic capture timestamp in seconds. Live cameras
implement the latest-frame contract. File and synthetic sources produce one frame per
read on demand, so video replay visits every decoded frame in file order. Their timestamps
record acquisition on the host. The video timeline is a separate concern for event scoring.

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

## Event scoring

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
