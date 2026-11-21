import importlib.util
from pathlib import Path

import cv2
import pytest

from rtdms_eating.config import load_camera_config
from rtdms_eating.datasets.face_roi import DEFAULT_MODEL_PATH

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("calibrate_roi", ROOT / "scripts/calibrate_roi.py")
calibrate_roi = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(calibrate_roi)


def test_rewrite_only_roi_box_preserves_line_endings(tmp_path):
    path = tmp_path / "camera.yaml"
    original = (
        b"# Keep me\r\nroi: # driver\r\n  mode: static\r\n"
        b"  box: [0, 0, 1, 1]  # keep this too\r\n"
        b"  square: true\r\nother:\r\n  box: [0, 0, 1, 1]\r\n"
    )
    path.write_bytes(original)
    backup = calibrate_roi.rewrite_box(path, (0.15, 0.1, 0.8, 0.9))
    assert backup.read_bytes() == original
    assert path.read_bytes() == original.replace(
        b"box: [0, 0, 1, 1]  #", b"box: [0.15, 0.1, 0.8, 0.9]  #"
    )


def test_headless_rhd_images_and_write(tmp_path):
    config = tmp_path / "camera.yaml"
    config.write_text(
        (ROOT / "configs/camera.yaml")
        .read_text(encoding="utf-8")
        .replace("drive_side: lhd", "drive_side: rhd")
        .replace("../../face/models/face_landmarker.task", DEFAULT_MODEL_PATH.as_posix())
    )
    snap, preview = tmp_path / "snapshot.jpg", tmp_path / "preview.jpg"
    calibrate_roi.main(
        [
            "--camera-config",
            str(config),
            "--source",
            "synthetic",
            "--headless",
            "--snapshot",
            str(snap),
            "--box",
            "0.1",
            "0.2",
            "0.6",
            "0.8",
            "--preview",
            str(preview),
            "--write",
        ]
    )
    assert load_camera_config(config).roi.box == pytest.approx((0.4, 0.2, 0.9, 0.8))
    assert cv2.imread(str(snap)).shape == (720, 1280, 3)
    assert cv2.imread(str(preview)).shape == (252, 448, 3)
