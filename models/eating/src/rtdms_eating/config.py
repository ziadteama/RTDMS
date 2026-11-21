"""Load and validate component YAML files without retaining process-wide state."""

from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from typing import Any, Literal, cast

import yaml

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


@dataclass(frozen=True)
class TemporalFilterConfig:
    ema_tau_s: float
    enter_threshold: float
    exit_threshold: float
    min_duration_s: float
    stale_after_s: float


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
    temporal_filter: TemporalFilterConfig


@dataclass(frozen=True)
class TrainConfig:
    data_dir: Path
    manifest_path: Path
    output_dir: Path
    batch_size: int
    lr: float
    epochs: int
    seed: int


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

    def section(self, key: str, required: str, optional: str = "") -> "_Section":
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
        enabled, model, cast(tuple[Channels, Channels, Channels], rows), distortion
    )


def load_camera_config(path: str | Path) -> CameraConfig:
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
    roi = root.section("roi", "mode box margin square")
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
        "roi_mode temporal_filter",
    )
    mean = cast(Channels, root.vector("mean", 3))
    std = cast(Channels, root.vector("std", 3))
    if any(not 0 <= item <= 1 for item in mean):
        raise ConfigError(f"{root.field('mean')}: expected values in [0, 1]")
    if any(not 0 < item <= 1 for item in std):
        raise ConfigError(f"{root.field('std')}: expected values in (0, 1]")
    providers = root.values["ort_providers"]
    if providers != ["CPUExecutionProvider"]:
        raise ConfigError(f"{root.field('ort_providers')}: expected [CPUExecutionProvider]")
    temporal = root.section(
        "temporal_filter", "ema_tau_s enter_threshold exit_threshold min_duration_s stale_after_s"
    )
    enter = temporal.number("enter_threshold", maximum=1)
    exit_threshold = temporal.number("exit_threshold", maximum=1)
    if exit_threshold >= enter:
        raise ConfigError(f"{temporal.field('exit_threshold')}: must be below enter_threshold")
    return InferenceConfig(
        model_path=root.path("model_path", path.parent),
        input_size=root.integer("input_size"),
        mean=mean,
        std=std,
        ort_providers=tuple(providers),
        intra_op_threads=root.integer("intra_op_threads"),
        inter_op_threads=root.integer("inter_op_threads"),
        roi_mode=cast(RoiMode, root.choice("roi_mode", "static", "full")),
        temporal_filter=TemporalFilterConfig(
            temporal.number("ema_tau_s", positive=True),
            enter,
            exit_threshold,
            temporal.number("min_duration_s"),
            temporal.number("stale_after_s", positive=True),
        ),
    )


def load_train_config(path: str | Path) -> TrainConfig:
    path = Path(path).resolve()
    root = _read(path, "data_dir manifest_path output_dir batch_size lr epochs seed")
    return TrainConfig(
        data_dir=root.path("data_dir", path.parent),
        manifest_path=root.path("manifest_path", path.parent),
        output_dir=root.path("output_dir", path.parent),
        batch_size=root.integer("batch_size"),
        lr=root.number("lr", positive=True),
        epochs=root.integer("epochs"),
        seed=root.integer("seed", minimum=0),
    )
