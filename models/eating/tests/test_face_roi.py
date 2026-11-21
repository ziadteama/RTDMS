"""Cover face ROI geometry, recording extraction and installation calibration."""

import importlib.util
import json
import logging
from contextlib import contextmanager, nullcontext
from dataclasses import replace
from itertools import pairwise
from pathlib import Path

import cv2
import numpy as np
import pytest
from test_prepare_data import job_for, write_test_video

from rtdms_eating.config import ConfigError, load_camera_config
from rtdms_eating.datasets import face_roi, prepare_data
from rtdms_eating.datasets.face_roi import DEFAULT_MODEL_PATH, FaceRoiParams, calibrate_face_roi
from rtdms_eating.datasets.preprocessing import RoiConfig, compute_roi
from rtdms_eating.datasets.sources import Inventory

ROOT = Path(__file__).resolve().parents[1]


def test_median_driver_selection_and_crop() -> None:
    grays = [np.zeros((200, 300), dtype=np.uint8)] * 3
    driver_faces = iter([(160, 60, 20, 30), (166, 62, 20, 32), (173, 64, 20, 34)])
    params = FaceRoiParams(min_detections=3)
    result = calibrate_face_roi(
        grays, params, lambda _: [(0, 35, 70, 70), (240, 70, 10, 10), next(driver_faces)]
    )
    assert result.ok
    assert result.n_frames == result.n_detections == 3
    assert result.median_face == (166, 62, 20, 32)
    assert result.spread == pytest.approx((6.5 / 32, 3 / 32, 0, 2 / 32))
    assert result.box_norm == pytest.approx((131.2 / 300, 42.8 / 200, 220.8 / 300, 132.4 / 200))


def test_clamp_and_cap_square() -> None:
    gray = np.zeros((100, 200), dtype=np.uint8)
    params = FaceRoiParams(min_detections=1, search_box=(0, 0, 1, 1))
    result = calibrate_face_roi([gray], params, lambda _: [(175, 0, 23, 40)])
    assert result.box_norm == pytest.approx((0.5, 0, 1, 1))
    assert compute_roi(gray.shape, RoiConfig("static", result.box_norm, 0)) == (100, 0, 200, 100)


def test_fallback_for_too_few_faces_or_high_spread() -> None:
    gray = np.zeros((100, 200), dtype=np.uint8)
    params = FaceRoiParams(min_detections=2)
    few = calibrate_face_roi([gray, gray], params, lambda _: [(0, 10, 30, 20)])
    assert not few.ok and few.reason == "too_few_detections" and few.box_norm is None
    faces = iter([[(80, 10, 20, 20)], [(150, 10, 20, 20)]])
    spread = calibrate_face_roi([gray, gray], params, lambda _: next(faces))
    assert not spread.ok and spread.reason == "face_spread" and spread.box_norm is None
    assert spread.n_detections == 2


def test_haar_detect_rescales_boxes() -> None:
    class Cascade:
        def detectMultiScale(self, image: np.ndarray, **kwargs: object) -> list[tuple]:
            assert image.shape == (360, 640)
            assert kwargs == {"scaleFactor": 1.1, "minNeighbors": 5, "minSize": (24, 24)}
            return [(100, 40, 30, 35)]

    gray = np.zeros((1080, 1920), dtype=np.uint8)
    assert face_roi.detect_faces(gray, Cascade()) == [(300, 120, 90, 105)]


@pytest.mark.parametrize(
    ("frame_hw", "search_box", "tile_px", "bounds"),
    [
        ((1080, 1920), (0.30, 0.10, 0.95, 1.0), 640, (576, 108, 1824, 1080)),
        ((100, 200), (0.75, 0.9, 1.0, 1.0), 640, (150, 90, 200, 100)),
        ((1080, 1920), (0.0, 0.0, 1.0, 1.0), 641, (0, 0, 1920, 1080)),
    ],
)
def test_search_tiles_cover_with_overlap(frame_hw, search_box, tile_px, bounds) -> None:
    height, width = frame_hw
    side = min(tile_px, height, width)
    tiles = face_roi.search_tiles(frame_hw, search_box, tile_px)
    xs = sorted({left for left, _, _, _ in tiles})
    ys = sorted({top for _, top, _, _ in tiles})
    x0, y0, x1, y1 = bounds
    assert {(left, top) for left, top, _, _ in tiles} == {(x, y) for x in xs for y in ys}
    assert xs[0] <= x0 and xs[-1] + side >= x1
    assert ys[0] <= y0 and ys[-1] + side >= y1
    for axis in (xs, ys):
        assert all(b - a <= 0.65 * side for a, b in pairwise(axis))
    for left, top, right, bottom in tiles:
        assert 0 <= left < right <= width and 0 <= top < bottom <= height
        assert right - left == bottom - top == side


def test_merge_tile_faces_keeps_larger_duplicate_and_distinct_faces() -> None:
    assert face_roi.merge_tile_faces(
        [(60, 60, 9, 9), (60, 60, 10, 10), (67, 60, 10, 10), (60, 60, 0, 10)]
    ) == [(60, 60, 10, 10), (67, 60, 10, 10)]


def test_mediapipe_tiles_map_to_frame_and_reuse_detector(monkeypatch: pytest.MonkeyPatch) -> None:
    gray = np.zeros((120, 200), dtype=np.uint8)
    gray[:] = np.arange(200, dtype=np.uint8)
    calls = []

    class FakeDetector:
        def __init__(self, path: Path) -> None:
            calls.append(path)

        def __call__(self, tile: np.ndarray) -> list[face_roi.Face]:
            assert tile.shape == (100, 100)
            left = int(tile[0, 0])
            calls.append(left)
            return [(115 - left, 30, 12 if left == 40 else 16, 16)]

        def close(self) -> None:
            calls.append("close")

    monkeypatch.setattr(face_roi, "MediaPipeDetector", FakeDetector)
    params = FaceRoiParams(search_box=(0.2, 0.25, 0.95, 1.0), tile_px=100)
    with face_roi.open_face_detector(params) as detect:
        assert detect(gray) == [(115, 50, 16, 16)]
        assert detect(gray) == [(115, 50, 16, 16)]
    assert calls == [params.model_path, 40, 90, 40, 90, "close"]


@pytest.mark.parametrize(
    ("old", "new", "field"),
    [
        ("face_calibrated", "adaptive", "roi_mode"),
        ("sample_frames: 40", "sample_frames: 0", "sample_frames"),
        ("sample_frames: 40", "sample_frames: 7", "min_detections"),
        ("k_side: 2.8", "k_side: 0", "k_side"),
        ("k_top: 0.6", "k_top: -1", "k_top"),
        ("max_spread: 0.5", "max_spread: .nan", "max_spread"),
        ("max_spread: 0.5", "max_spread: .inf", "max_spread"),
        ("max_spread: 0.5", "max_spread: -.inf", "max_spread"),
        ("max_spread: 0.5", "max_spread: 0", "max_spread"),
        ("max_spread: 0.5", "max_spread: -0.1", "max_spread"),
        ("tile_px: 640", "tile_px: 0", "tile_px"),
        ("search_box: [0.30", "search_box: [0.99", "search_box"),
        ("backend: mediapipe", "backend: unknown", "backend"),
        ("backend: mediapipe", "backend: haar", "cascade_path"),
        ("../../face/models/face_landmarker.task", "missing.task", "model_path"),
        (
            "# cascade_path: path/to/haarcascade_frontalface_default.xml",
            "cascade_path: ''",
            "cascade_path",
        ),
        ("max_spread: 0.5", "unknown: 1", "unknown"),
    ],
)
def test_data_config_validation(tmp_path: Path, old: str, new: str, field: str) -> None:
    path = tmp_path / "data.yaml"
    content = (ROOT / "configs/data_v2.yaml").read_text(encoding="utf-8")
    path.write_text(content.replace(old, new), encoding="utf-8")
    with pytest.raises(ConfigError, match=field):
        prepare_data.load_data_config(path)


def test_camera_and_dataset_defaults_match(tmp_path: Path) -> None:
    camera = ROOT / "configs/camera.yaml"
    cfg = prepare_data.load_data_config(ROOT / "configs/data_v2.yaml")
    assert cfg.face_roi == load_camera_config(camera).face_calibration == FaceRoiParams()
    invalid = tmp_path / "camera.yaml"
    original = camera.read_text(encoding="utf-8")
    invalid.write_text(original.replace("min_detections: 8", "min_detections: 0"), encoding="utf-8")
    with pytest.raises(ConfigError, match="min_detections"):
        load_camera_config(invalid)


def test_data_config_resolves_haar_cascade(tmp_path: Path) -> None:
    content = (ROOT / "configs/data_v2.yaml").read_text(encoding="utf-8")
    content = content.replace("backend: mediapipe", "backend: haar").replace(
        "# cascade_path: path/to/haarcascade_frontalface_default.xml",
        "cascade_path: local.xml",
    )
    cascade_path = tmp_path / "local.xml"
    cascade_path.touch()
    path = tmp_path / "data.yaml"
    path.write_text(content, encoding="utf-8")
    params = prepare_data.load_data_config(path).face_roi
    assert params.backend == "haar"
    assert params.cascade_path == cascade_path


def test_data_config_defaults_to_mediapipe(tmp_path: Path) -> None:
    model_path = tmp_path / "models/face/models/face_landmarker.task"
    model_path.parent.mkdir(parents=True)
    model_path.touch()
    path = tmp_path / "models/eating/configs/data.yaml"
    path.parent.mkdir(parents=True)
    content = (ROOT / "configs/data_v2.yaml").read_text(encoding="utf-8")
    path.write_text(
        content.replace("    backend: mediapipe\n", "").replace(
            "    model_path: ../../face/models/face_landmarker.task\n", ""
        ),
        encoding="utf-8",
    )
    params = prepare_data.load_data_config(path).face_roi
    assert params.backend == "mediapipe"
    assert params.model_path == model_path


@pytest.mark.parametrize(
    ("backend", "field"), [("haar", "cascade_path"), ("mediapipe", "model_path")]
)
def test_backend_requires_local_asset(tmp_path: Path, backend: str, field: str) -> None:
    params = FaceRoiParams(backend=backend, **{field: tmp_path / "missing"})
    with pytest.raises(OSError, match=field), face_roi.open_face_detector(params):
        pass


def test_mediapipe_blank_frame() -> None:
    pytest.importorskip("mediapipe.tasks.python.vision")
    with face_roi.open_face_detector(FaceRoiParams()) as detect:
        assert detect(np.zeros((720, 1280), dtype=np.uint8)) == []


def test_prepare_face_roi_report_fingerprint_and_fallback(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    job = job_for(tmp_path)
    recording = job.recording
    write_test_video(recording.path, width=128, height=96, count=12)
    monkeypatch.setattr(prepare_data, "syndd_segments", lambda *_: Inventory([recording]))
    monkeypatch.setattr(prepare_data, "dad_clips", lambda *_: Inventory())
    split = tmp_path / "split.json"
    split.write_text('{"train": [], "val": ["syndd_1"], "test": []}', encoding="utf-8")
    cfg = replace(
        prepare_data.load_data_config(ROOT / "configs/data_v2.yaml"),
        split_file=split,
        out_root=job.out_root,
        workers=1,
    )
    boxes = [(55, 20, 16, 16)]
    seen = []

    def detect(gray: np.ndarray) -> list[face_roi.Face]:
        seen.append(gray.shape)
        return boxes

    @contextmanager
    def fake_detector(params):
        assert params.backend == "mediapipe"
        yield detect

    monkeypatch.setattr(face_roi, "open_face_detector", fake_detector)

    def run() -> tuple[dict[str, str], str, str]:
        stats = prepare_data.prepare(cfg, logging.getLogger(__name__))
        (row,) = prepare_data.read_csv(cfg.out_root / "roi_calibration.csv")
        marker = job.directory("streams") / "_done.json"
        fingerprint = json.loads(marker.read_text(encoding="utf-8"))["fingerprint"]
        return row, fingerprint, stats.read_text(encoding="utf-8")

    first, fingerprint, stats = run()
    assert seen == [(96, 128)] * 12
    assert first["ok"] == "True" and first["n_detections"] == "12"
    assert first["face_h_px"] == "16.0" and first["fallback_used"] == "False"
    assert "Calibrated crop side" in stats
    boxes[:] = [(75, 20, 16, 16)]
    revised, new_fingerprint, _ = run()
    assert first["box"] != revised["box"] and fingerprint != new_fingerprint
    boxes.clear()
    fallback, fallback_fingerprint, stats = run()
    assert fallback["fallback_used"] == "True" and fallback["reason"] == "too_few_detections"
    assert json.loads(fallback["box"]) == list(cfg.syndd_roi.box)
    assert fallback["crop_side_px"] == "96"
    assert fallback_fingerprint != new_fingerprint
    assert "Static fallbacks: 1/1" in stats
    summary = json.loads((cfg.out_root / "stats.json").read_text(encoding="utf-8"))
    assert summary["roi_calibration"]["static_fallbacks"] == 1

    static_root = tmp_path / "static"
    prepare_data.prepare(
        replace(cfg, face_roi=None, out_root=static_root), logging.getLogger(__name__)
    )
    static_marker = static_root / (job.directory("streams") / "_done.json").relative_to(
        cfg.out_root
    )
    assert (
        json.loads(static_marker.read_text(encoding="utf-8"))["fingerprint"] == fallback_fingerprint
    )
    static_crops = sorted(static_marker.parent.glob("*.jpg"))
    assert len(static_crops) == 12
    for crop in static_crops:
        assert crop.read_bytes() == (job.directory("streams") / crop.name).read_bytes()
    assert not (static_root / "roi_calibration.csv").exists()


def test_auto_face_synthetic_camera(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    spec = importlib.util.spec_from_file_location(
        "calibrate_roi", ROOT / "scripts/calibrate_roi.py"
    )
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    camera = tmp_path / "camera.yaml"
    original = (ROOT / "configs/camera.yaml").read_text(encoding="utf-8")
    camera.write_text(
        original.replace("min_detections: 8", "min_detections: 2")
        .replace("sample_frames: 40", "sample_frames: 2")
        .replace("k_side: 2.8", "k_side: 3.0")
        .replace("k_top: 0.6", "k_top: 0.25")
        .replace("drive_side: lhd", "drive_side: rhd")
        .replace("../../face/models/face_landmarker.task", DEFAULT_MODEL_PATH.as_posix()),
        encoding="utf-8",
    )
    boxes = [(300, 160, 80, 80)]
    monkeypatch.setattr(face_roi, "open_face_detector", lambda _: nullcontext(lambda gray: boxes))
    preview = tmp_path / "preview.jpg"
    args = [
        "--camera-config",
        str(camera),
        "--source",
        "synthetic",
        "--auto-face",
        "--preview",
        str(preview),
        "--write",
    ]
    module.main(args)
    roi = load_camera_config(camera).roi
    assert roi.box == pytest.approx((1 - 460 / 1280, 140 / 720, 1 - 220 / 1280, 380 / 720))
    assert roi.margin == 0 and roi.square
    assert cv2.imread(str(preview)).shape == (252, 448, 3)
    calibrated = camera.read_bytes()
    boxes.clear()
    module.main(args)
    assert camera.read_bytes() == calibrated
