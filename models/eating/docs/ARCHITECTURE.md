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
flag. Future inference will use that flag and frame availability to determine UNCERTAIN.
