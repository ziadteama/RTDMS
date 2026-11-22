"""Load and validate component YAML files without retaining process-wide state."""

from __future__ import annotations

from dataclasses import dataclass, field
from math import isfinite
from pathlib import Path
from typing import TYPE_CHECKING, Any, Literal, cast

import yaml

from rtdms_eating.inference.temporal_filter import ACTIVITIES, FilterParams

if TYPE_CHECKING:
    from rtdms_eating.datasets.face_roi import FaceRoiParams
    from rtdms_eating.datasets.preprocessing import Channels, RoiConfig

RoiMode = Literal["static", "full"]
CameraSource = Literal["picamera2", "webcam", "video", "synthetic"]
DriveSide = Literal["lhd", "rhd"]
CalibrationModel = Literal["pinhole", "fisheye"]


class ConfigError(ValueError):
    """A configuration file could not be loaded or validated."""


@dataclass(frozen=True)
class CalibrationConfig:
    enabled: bool
    model: CalibrationModel | None
    K: tuple[Channels, Channels, Channels] | None
    D: tuple[float, ...] | None


@dataclass(frozen=True)
class QualityConfig:
    min_mean: float
    min_std: float


@dataclass(frozen=True)
class CameraConfig:
    source: CameraSource
    width: int
    height: int
    fps: float
    webcam_index: int
    video_path: Path | None
    picamera2_controls: dict[str, Any]
    drive_side: DriveSide
    roi: RoiConfig
    calibration: CalibrationConfig | None
    quality: QualityConfig
    face_calibration: FaceRoiParams | None = None


@dataclass(frozen=True)
class TemporalModelConfig:
    enabled: bool = False
    model_path: Path | None = None
    fusion: str = "temporal"


@dataclass(frozen=True)
class InferenceConfig:
    model_path: Path
    input_size: int
    mean: Channels
    std: Channels
    ort_providers: tuple[str, ...]
    intra_op_threads: int
    inter_op_threads: int
    roi_mode: RoiMode
    temporal: FilterParams
    temporal_model: TemporalModelConfig = TemporalModelConfig()


@dataclass(frozen=True)
class TrainDataConfig:
    out_root: Path
    manifests: dict[str, Path]


@dataclass(frozen=True)
class EarlyStoppingConfig:
    metric: str
    patience: int


@dataclass(frozen=True)
class TrainConfig:
    data: TrainDataConfig
    image_size: int
    mean: Channels
    std: Channels
    pretrained: bool
    dropout: float
    batch_size: int
    num_workers: int
    epochs: int
    lr: float
    weight_decay: float
    warmup_epochs: int
    schedule: str
    label_smoothing: float
    sampler: str
    class_weights: str
    amp: bool
    early_stopping: EarlyStoppingConfig
    seed: int
    deterministic: bool
    out_dir: Path
    log_every: int
    augmentation: dict[str, float]
    source_weights: dict[str, float] = field(default_factory=dict)


class _Section:
    def __init__(self, value: object, location: str, required: str, optional: str = "") -> None:
        self.location = location
        if not isinstance(value, dict):
            raise ConfigError(f"{location}: expected a mapping")
        required_keys = set(required.split())
        unknown = value.keys() - required_keys - set(optional.split())
        missing = required_keys - value.keys()
        if unknown:
            raise ConfigError(f"{location}: unknown keys {', '.join(sorted(map(repr, unknown)))}")
        if missing:
            raise ConfigError(f"{location}: missing keys {', '.join(sorted(missing))}")
        self.values = value

    def field(self, key: str) -> str:
        return f"{self.location}.{key}"

    def section(self, key: str, required: str, optional: str = "") -> _Section:
        return _Section(self.values[key], self.field(key), required, optional)

    def choice(self, key: str, *choices: str) -> str:
        value = self.values[key]
        if not isinstance(value, str) or value not in choices:
            raise ConfigError(f"{self.field(key)}: expected one of {', '.join(choices)}")
        return value

    def integer(self, key: str, minimum: int = 1) -> int:
        value = self.values[key]
        if type(value) is not int or value < minimum:
            raise ConfigError(f"{self.field(key)}: expected an integer >= {minimum}")
        return value

    def boolean(self, key: str) -> bool:
        value = self.values[key]
        if not isinstance(value, bool):
            raise ConfigError(f"{self.field(key)}: expected a boolean")
        return value

    def number(
        self,
        key: str,
        minimum: float = 0,
        maximum: float = float("inf"),
        *,
        positive: bool = False,
    ) -> float:
        number = _number(self.values[key], self.field(key))
        if not minimum <= number <= maximum or (positive and number <= 0):
            requirement = "> 0" if positive else f"in [{minimum}, {maximum}]"
            raise ConfigError(f"{self.field(key)}: expected a number {requirement}")
        return number

    def vector(self, key: str, *lengths: int) -> tuple[float, ...]:
        return _vector(self.values[key], self.field(key), lengths)

    def path(self, key: str, base: Path) -> Path:
        value = self.values[key]
        if not isinstance(value, str) or not value.strip() or "\x00" in value:
            raise ConfigError(f"{self.field(key)}: expected a non-empty path")
        try:
            return (base / value).resolve()
        except (OSError, RuntimeError, ValueError) as exc:
            raise ConfigError(f"{self.field(key)}: invalid path: {exc}") from exc


def _number(value: object, location: str) -> float:
    if type(value) in (int, float):
        try:
            number = float(value)
            if isfinite(number):
                return number
        except OverflowError:
            pass
    raise ConfigError(f"{location}: expected a finite number")


def _vector(value: object, location: str, lengths: tuple[int, ...]) -> tuple[float, ...]:
    if not isinstance(value, list) or len(value) not in lengths:
        raise ConfigError(f"{location}: expected a numeric list with length in {lengths}")
    return tuple(_number(item, f"{location}[{i}]") for i, item in enumerate(value))


def _read(path: Path, required: str, optional: str = "") -> _Section:
    try:
        value = yaml.safe_load(path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, ValueError, yaml.YAMLError) as exc:
        raise ConfigError(f"{path}: {exc}") from exc
    return _Section(value, str(path), required, optional)


def _calibration(root: _Section) -> CalibrationConfig | None:
    if root.values.get("calibration") is None:
        return None
    section = root.section("calibration", "enabled", "model K D")
    enabled = section.boolean("enabled")
    if not enabled and all(section.values.get(key) is None for key in ("model", "K", "D")):
        return CalibrationConfig(False, None, None, None)

    section = root.section("calibration", "enabled model K D")
    model = cast(CalibrationModel, section.choice("model", "pinhole", "fisheye"))
    matrix = section.values.get("K")
    if not isinstance(matrix, list) or len(matrix) != 3:
        raise ConfigError(f"{section.field('K')}: expected a 3x3 intrinsic matrix")
    rows = tuple(_vector(row, f"{section.field('K')}[{i}]", (3,)) for i, row in enumerate(matrix))
    if rows[0][0] <= 0 or rows[1][1] <= 0 or rows[2] != (0, 0, 1):
        raise ConfigError(f"{section.field('K')}: invalid intrinsic matrix")
    distortion = section.vector("D", *((4,) if model == "fisheye" else (4, 5, 8, 12, 14)))
    return CalibrationConfig(
        enabled, model, cast("tuple[Channels, Channels, Channels]", rows), distortion
    )


def load_face_roi_params(parent: _Section, key: str, base: Path) -> FaceRoiParams:
    from rtdms_eating.datasets.face_roi import FaceRoiParams

    section = parent.section(
        key,
        "",
        "sample_frames k_side k_top min_detections search_box max_spread "
        "cascade_path backend model_path tile_px",
    )
    defaults = FaceRoiParams()
    sample_frames = (
        section.integer("sample_frames")
        if "sample_frames" in section.values
        else defaults.sample_frames
    )
    min_detections = (
        section.integer("min_detections")
        if "min_detections" in section.values
        else defaults.min_detections
    )
    if min_detections > sample_frames:
        raise ConfigError(f"{section.field('min_detections')}: exceeds sample_frames")
    x0, y0, x1, y1 = (
        section.vector("search_box", 4) if "search_box" in section.values else defaults.search_box
    )
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ConfigError(f"{section.field('search_box')}: expected an ordered box in [0, 1]")

    def number(name: str, default: float) -> float:
        return section.number(name) if name in section.values else default

    k_side = number("k_side", defaults.k_side)
    k_top = number("k_top", defaults.k_top)
    if k_side < 1 + k_top:
        raise ConfigError(f"{section.field('k_side')}: must cover the face and k_top padding")
    max_spread = (
        section.number("max_spread", positive=True)
        if "max_spread" in section.values
        else defaults.max_spread
    )
    tile_px = (
        section.integer("tile_px", minimum=2) if "tile_px" in section.values else defaults.tile_px
    )
    backend = (
        section.choice("backend", "mediapipe", "haar")
        if "backend" in section.values
        else defaults.backend
    )
    model_path = (
        section.path("model_path", base)
        if "model_path" in section.values
        else (base / "../../face/models/face_landmarker.task").resolve()
    )
    cascade_path = section.path("cascade_path", base) if "cascade_path" in section.values else None
    asset_key, asset_path = (
        ("model_path", model_path) if backend == "mediapipe" else ("cascade_path", cascade_path)
    )
    if asset_path is None or not asset_path.is_file():
        raise ConfigError(
            f"{section.field(asset_key)}: expected an existing file (got {asset_path})"
        )
    return FaceRoiParams(
        sample_frames,
        k_side,
        k_top,
        min_detections,
        (x0, y0, x1, y1),
        max_spread,
        cascade_path,
        backend,
        model_path,
        tile_px,
    )


def load_camera_config(path: str | Path) -> CameraConfig:
    from rtdms_eating.datasets.preprocessing import RoiConfig

    path = Path(path).resolve()
    root = _read(
        path,
        "source width height fps webcam_index video_path drive_side roi quality",
        "picamera2_controls calibration",
    )
    source = cast(CameraSource, root.choice("source", "picamera2", "webcam", "video", "synthetic"))
    side = cast(DriveSide, root.choice("drive_side", "lhd", "rhd"))
    video_path = None
    if root.values["video_path"] is not None or source == "video":
        video_path = root.path("video_path", path.parent)
    controls = root.values.get("picamera2_controls", {})
    if not isinstance(controls, dict) or any(not isinstance(key, str) for key in controls):
        location = root.field("picamera2_controls")
        raise ConfigError(f"{location}: expected a mapping with string keys")
    roi = root.section("roi", "mode box margin square", "face_calibration")
    x0, y0, x1, y1 = roi.vector("box", 4)
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ConfigError(f"{roi.field('box')}: expected an ordered box in [0, 1]")
    quality = root.section("quality", "min_mean min_std")
    return CameraConfig(
        source=source,
        width=root.integer("width"),
        height=root.integer("height"),
        fps=root.number("fps", positive=True),
        webcam_index=root.integer("webcam_index", minimum=0),
        video_path=video_path,
        picamera2_controls=controls,
        drive_side=side,
        roi=RoiConfig(
            cast(RoiMode, roi.choice("mode", "static", "full")),
            (x0, y0, x1, y1),
            roi.number("margin", maximum=1),
            roi.boolean("square"),
            rhd=side == "rhd",
        ),
        calibration=_calibration(root),
        face_calibration=(
            load_face_roi_params(roi, "face_calibration", path.parent)
            if "face_calibration" in roi.values
            else None
        ),
        quality=QualityConfig(
            quality.number("min_mean", maximum=255),
            quality.number("min_std", maximum=127.5),
        ),
    )


def load_inference_config(path: str | Path) -> InferenceConfig:
    path = Path(path).resolve()
    root = _read(
        path,
        "model_path input_size mean std ort_providers intra_op_threads inter_op_threads "
        "roi_mode temporal",
        "temporal_model",
    )
    mean = cast("Channels", root.vector("mean", 3))
    std = cast("Channels", root.vector("std", 3))
    if any(not 0 <= item <= 1 for item in mean):
        raise ConfigError(f"{root.field('mean')}: expected values in [0, 1]")
    if any(not 0 < item <= 1 for item in std):
        raise ConfigError(f"{root.field('std')}: expected values in (0, 1]")
    providers = root.values["ort_providers"]
    if providers != ["CPUExecutionProvider"]:
        raise ConfigError(f"{root.field('ort_providers')}: expected [CPUExecutionProvider]")
    durations = "ema_tau_s min_on_s min_off_s switch_min_s stale_s reset_gap_s warmup_s"
    temporal = root.section(
        "temporal", f"{durations} enter exit uncertain_max_p", "enabled_activities"
    )
    enabled = temporal.values.get("enabled_activities", list(ACTIVITIES))
    if not isinstance(enabled, list):
        raise ConfigError(f"{temporal.field('enabled_activities')}: expected a list")
    enter = temporal.section("enter", " ".join(ACTIVITIES))
    exit_section = temporal.section("exit", " ".join(ACTIVITIES))
    try:
        params = FilterParams(
            enabled_activities=tuple(enabled),
            enter={name: enter.number(name, maximum=1, positive=True) for name in ACTIVITIES},
            exit={name: exit_section.number(name, maximum=1) for name in ACTIVITIES},
            uncertain_max_p=temporal.number("uncertain_max_p", maximum=1),
            **{name: temporal.number(name) for name in durations.split()},
        )
    except ValueError as exc:
        raise ConfigError(f"{temporal.location}: {exc}") from exc

    temporal_model = TemporalModelConfig()
    if "temporal_model" in root.values:
        section = root.section("temporal_model", "enabled", "model_path fusion")
        enabled = section.boolean("enabled")
        model_path = (
            section.path("model_path", path.parent) if "model_path" in section.values else None
        )
        if enabled and model_path is None:
            raise ConfigError(f"{section.field('model_path')}: required when enabled")
        fusion = (
            section.choice("fusion", "temporal", "mean")
            if "fusion" in section.values
            else "temporal"
        )
        temporal_model = TemporalModelConfig(enabled, model_path, fusion)

    return InferenceConfig(
        model_path=root.path("model_path", path.parent),
        input_size=root.integer("input_size"),
        mean=mean,
        std=std,
        ort_providers=tuple(providers),
        intra_op_threads=root.integer("intra_op_threads"),
        inter_op_threads=root.integer("inter_op_threads"),
        roi_mode=cast(RoiMode, root.choice("roi_mode", "static", "full")),
        temporal=params,
        temporal_model=temporal_model,
    )


def load_train_config(path: str | Path) -> TrainConfig:
    path = Path(path).resolve()
    root = _read(
        path,
        "data image_size mean std pretrained dropout batch_size num_workers epochs lr "
        "weight_decay warmup_epochs schedule label_smoothing sampler class_weights amp "
        "early_stopping seed deterministic out_dir log_every augmentation",
        "source_weights",
    )
    data = root.section("data", "out_root manifests")
    out_root = data.path("out_root", path.parent)
    manifests = data.section("manifests", "train val", "streams_val streams_test")
    stopping = root.section("early_stopping", "metric patience")
    names = "affine brightness_contrast gamma noise blur ir_sim horizontal_flip"
    augmentation = root.section("augmentation", names)
    image_size = root.integer("image_size")
    std = cast("Channels", root.vector("std", 3))
    if image_size != 224 or min(std) <= 0:
        raise ConfigError(f"{path}: expected 224x224 crops and positive normalization std")
    sampler = root.choice("sampler", "none", "class_balanced", "source_class_balanced")
    weights = root.choice("class_weights", "none", "inverse_sqrt")
    if sampler != "none" and weights != "none":
        raise ConfigError(f"{path}: class balancing requires class_weights: none")
    multipliers = root.values.get("source_weights", {})
    if not isinstance(multipliers, dict) or any(
        not isinstance(source, str) or not source.strip() for source in multipliers
    ):
        raise ConfigError(f"{path}: source_weights must map source names to positive numbers")
    source_weights = {
        source: _number(value, f"source_weights.{source}") for source, value in multipliers.items()
    }
    if any(value <= 0 for value in source_weights.values()):
        raise ConfigError(f"{path}: source_weights must be positive")
    if source_weights and sampler != "source_class_balanced":
        raise ConfigError(f"{path}: source_weights require sampler: source_class_balanced")
    return TrainConfig(
        data=TrainDataConfig(
            out_root, {key: manifests.path(key, out_root) for key in manifests.values}
        ),
        image_size=image_size,
        mean=cast("Channels", root.vector("mean", 3)),
        std=std,
        pretrained=root.boolean("pretrained"),
        dropout=root.number("dropout", maximum=1),
        batch_size=root.integer("batch_size", minimum=2),
        num_workers=root.integer("num_workers", minimum=0),
        epochs=root.integer("epochs"),
        lr=root.number("lr", positive=True),
        weight_decay=root.number("weight_decay"),
        warmup_epochs=root.integer("warmup_epochs", minimum=0),
        schedule=root.choice("schedule", "cosine"),
        label_smoothing=root.number("label_smoothing", maximum=1),
        sampler=sampler,
        source_weights=source_weights,
        class_weights=weights,
        amp=root.boolean("amp"),
        early_stopping=EarlyStoppingConfig(
            stopping.choice("metric", "val_macro_f1"), stopping.integer("patience")
        ),
        seed=root.integer("seed", minimum=0),
        deterministic=root.boolean("deterministic"),
        out_dir=root.path("out_dir", path.parent),
        log_every=root.integer("log_every"),
        augmentation={key: augmentation.number(key, maximum=1) for key in names.split()},
    )
