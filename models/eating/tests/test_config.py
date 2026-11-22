from dataclasses import FrozenInstanceError
from pathlib import Path
from typing import Any

import pytest
import yaml

from rtdms_eating.config import (
    ConfigError,
    load_camera_config,
    load_inference_config,
    load_train_config,
)
from rtdms_eating.datasets.face_roi import DEFAULT_MODEL_PATH

ROOT = Path(__file__).resolve().parents[1]
CONFIGS = ROOT / "configs"


def test_repository_configs_load() -> None:
    camera = load_camera_config(CONFIGS / "camera.yaml")
    inference = load_inference_config(CONFIGS / "inference.yaml")
    train = load_train_config(CONFIGS / "train.yaml")
    assert (camera.width, camera.height, camera.fps) == (1280, 720, 30)
    assert camera.calibration is not None and not camera.calibration.enabled
    assert camera.picamera2_controls == {}
    assert inference.input_size == 224
    assert inference.model_path == ROOT / "artifacts" / "eating_v2.onnx"
    assert inference.ort_providers == ("CPUExecutionProvider",)
    assert inference.temporal.enabled_activities == ("DRINKING",)
    assert inference.temporal_model.enabled
    assert inference.temporal_model.model_path == ROOT / "artifacts" / "eating_gru_v2.onnx"
    assert inference.temporal_model.fusion == "temporal"
    assert train.data.manifests["train"] == train.data.out_root / "frames_train.csv"
    assert train.seed == 42
    with pytest.raises(FrozenInstanceError):
        camera.width = 0  # type: ignore[misc]


def test_inference_config_defaults_to_both_activities(tmp_path: Path) -> None:
    data = yaml.safe_load((CONFIGS / "inference.yaml").read_text(encoding="utf-8"))
    del data["temporal"]["enabled_activities"]
    path = tmp_path / "inference.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    assert load_inference_config(path).temporal.enabled_activities == ("EATING", "DRINKING")


def test_controls_and_relative_video_path(tmp_path: Path) -> None:
    data = yaml.safe_load((CONFIGS / "camera.yaml").read_text(encoding="utf-8"))
    data.update(
        source="video",
        video_path="assets/input.avi",
        drive_side="rhd",
        picamera2_controls={"ExposureTime": 5000, "FrameDurationLimits": [10000, 33000]},
    )
    del data["calibration"]
    data["roi"]["face_calibration"]["model_path"] = DEFAULT_MODEL_PATH.as_posix()
    config = tmp_path / "camera.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    camera = load_camera_config(config)
    assert camera.video_path == tmp_path / "assets" / "input.avi"
    assert camera.roi.rhd
    assert camera.calibration is None
    assert camera.picamera2_controls == data["picamera2_controls"]


@pytest.mark.parametrize(
    ("updates", "message"),
    [
        ({"width": True}, r"\.width.*integer"),
        ({"fps": float("nan")}, r"\.fps.*finite"),
        ({"source": "network"}, r"\.source.*expected one of"),
        ({"source": "video"}, r"\.video_path.*path"),
        ({"mystery": 1}, "unknown keys.*mystery"),
        ({"roi": {"mode": "full"}}, r"\.roi.*missing keys.*box"),
        (
            {"roi": {"mode": "static", "box": [0.8, 0, 0.2, 1], "square": True, "margin": 0}},
            r"\.roi\.box.*ordered",
        ),
        ({"calibration": {"enabled": True}}, r"\.calibration.*missing keys"),
        ({"calibration": {"enabled": True, "model": "pinhole", "K": [1], "D": []}}, r"\.K.*3x3"),
    ],
)
def test_invalid_camera_values(tmp_path: Path, updates: dict[str, Any], message: str) -> None:
    data = yaml.safe_load((CONFIGS / "camera.yaml").read_text(encoding="utf-8"))
    data.update(updates)
    config = tmp_path / "camera.yaml"
    config.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=message):
        load_camera_config(config)


def test_invalid_inference_and_missing_train_key(tmp_path: Path) -> None:
    inference = yaml.safe_load((CONFIGS / "inference.yaml").read_text(encoding="utf-8"))
    inference["std"][1] = 0
    path = tmp_path / "inference.yaml"
    path.write_text(yaml.safe_dump(inference), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"\.std"):
        load_inference_config(path)
    train = yaml.safe_load((CONFIGS / "train.yaml").read_text(encoding="utf-8"))
    del train["batch_size"]
    path.write_text(yaml.safe_dump(train), encoding="utf-8")
    with pytest.raises(ConfigError, match="missing keys.*batch_size"):
        load_train_config(path)


def test_temporal_model_config(tmp_path: Path) -> None:
    data = yaml.safe_load((CONFIGS / "inference.yaml").read_text(encoding="utf-8"))
    data["temporal_model"] = {"enabled": True, "model_path": "head.onnx", "fusion": "mean"}
    path = tmp_path / "inference.yaml"
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    model = load_inference_config(path).temporal_model
    assert model.enabled and model.fusion == "mean"
    assert model.model_path == tmp_path / "head.onnx"
    del data["temporal_model"]["model_path"]
    path.write_text(yaml.safe_dump(data), encoding="utf-8")
    with pytest.raises(ConfigError, match=r"\.temporal_model\.model_path"):
        load_inference_config(path)


def test_malformed_yaml_includes_filename(tmp_path: Path) -> None:
    path = tmp_path / "broken.yaml"
    path.write_text("roi: [", encoding="utf-8")
    with pytest.raises(ConfigError, match=r"broken\.yaml"):
        load_camera_config(path)
