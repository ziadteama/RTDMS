from pathlib import Path

import numpy as np
import pytest

from rtdms_eating.config import CalibrationConfig, CalibrationModel, load_camera_config
from rtdms_eating.datasets.preprocessing import (
    RoiConfig,
    Undistorter,
    compute_roi,
    crop_and_resize,
    frame_quality,
    normalize,
    preprocess,
    to_gray,
)

MEAN = (0.485, 0.456, 0.406)
STD = (0.229, 0.224, 0.225)


def test_gray_inputs_share_memory() -> None:
    gray = np.arange(16, dtype=np.uint8).reshape(4, 4)
    assert to_gray(gray) is gray
    singleton = gray[..., None]
    converted = to_gray(singleton)
    assert np.shares_memory(converted, singleton)
    np.testing.assert_array_equal(converted, gray)


@pytest.mark.parametrize("channels", [3, 4])
def test_color_conversion_uses_bgr_order(channels: int) -> None:
    frame = np.zeros((1, 3, channels), dtype=np.uint8)
    frame[0, :, :3] = np.eye(3, dtype=np.uint8) * 255
    if channels == 4:
        frame[..., 3] = [10, 20, 30]
    gray = to_gray(frame)
    assert gray.dtype == np.uint8
    np.testing.assert_array_equal(gray, [[29, 150, 76]])


def test_reject_invalid_gray_input() -> None:
    with pytest.raises(ValueError, match="uint8"):
        to_gray(np.zeros((2, 2), dtype=np.float32))
    with pytest.raises(ValueError, match="channels"):
        to_gray(np.zeros((2, 2, 2), dtype=np.uint8))


def test_roi_mirror_and_margin() -> None:
    box = (0.125, 0.25, 0.375, 0.75)
    assert compute_roi((80, 160), RoiConfig("static", box, 0, False)) == (20, 20, 60, 60)
    mirrored = RoiConfig("static", box, 0.125, False, rhd=True)
    assert compute_roi((80, 160), mirrored) == (95, 15, 145, 65)


def test_roi_squaring_shifts_inside_frame() -> None:
    cfg = RoiConfig("static", (0.0, 0.25, 0.125, 0.75), margin=0)
    assert compute_roi((80, 160), cfg) == (0, 20, 40, 60)


def test_roi_constrains_oversize_axis() -> None:
    cfg = RoiConfig("static", (0.0, 0.25, 0.75, 0.75), margin=0)
    assert compute_roi((80, 160), cfg) == (0, 0, 120, 80)


def test_roi_contains_random_configured_boxes() -> None:
    rng = np.random.default_rng(20)
    height, width = 77, 151
    for _ in range(100):
        x0, x1 = sorted(rng.random(2))
        y0, y1 = sorted(rng.random(2))
        for rhd in (False, True):
            cfg = RoiConfig("static", (x0, y0, x1, y1), rhd=rhd)
            left, top, right, bottom = compute_roi((height, width), cfg)
            orig_left, orig_right = (1 - x1, 1 - x0) if rhd else (x0, x1)
            assert 0 <= left <= orig_left * width < orig_right * width <= right <= width
            assert 0 <= top <= y0 * height < y1 * height <= bottom <= height


@pytest.mark.parametrize("shape", [(20, 40), (40, 20)])
def test_full_roi_letterboxes(shape: tuple[int, int]) -> None:
    gray = np.full(shape, 255, dtype=np.uint8)
    box = compute_roi(shape, RoiConfig("full", (0, 0, 1, 1)))
    assert box == (0, 0, shape[1], shape[0])
    image = crop_and_resize(gray, box, size=32, letterbox=True)
    assert image.shape == (32, 32)
    expected = np.zeros((32, 32), dtype=np.uint8)
    if shape[0] < shape[1]:
        expected[8:24, :] = 255
    else:
        expected[:, 8:24] = 255
    np.testing.assert_array_equal(image, expected)


def test_normalize() -> None:
    img = np.array([[0, 128, 255]], dtype=np.uint8)
    tensor = normalize(img, (0.0, 0.5, 1.0), (1.0, 0.5, 0.25))
    assert tensor.shape == (3, 1, 3)
    assert tensor.dtype == np.float32
    assert tensor.flags.c_contiguous
    mid = 128 / 255
    np.testing.assert_allclose(
        tensor[:, 0, :],
        [[0, mid, 1], [-1, 2 * mid - 1, 1], [-4, 4 * (mid - 1), 0]],
        atol=1e-7,
    )


def test_preprocess() -> None:
    frame = np.zeros((40, 80, 3), dtype=np.uint8)
    frame[10:30, 20:40] = 255
    cfg = RoiConfig("static", (0.25, 0.25, 0.5, 0.75), margin=0)
    tensor, box = preprocess(frame, cfg, 224, MEAN, STD)
    assert box == (20, 10, 40, 30)
    assert tensor.shape == (3, 224, 224)
    assert tensor.dtype == np.float32
    expected = normalize(np.full((224, 224), 255, dtype=np.uint8), MEAN, STD)
    np.testing.assert_array_equal(tensor, expected)


def test_disabled_or_missing_undistorter() -> None:
    config = Path(__file__).resolve().parents[1] / "configs" / "camera.yaml"
    assert Undistorter.from_config(load_camera_config(config).calibration, (40, 80)) is None
    assert Undistorter.from_config(None, (40, 80)) is None


@pytest.mark.parametrize("model", ["pinhole", "fisheye"])
def test_undistorter_preserves_shape(model: CalibrationModel) -> None:
    # Test intrinsics only. Deployment uses measured calibration for the actual camera.
    calibration = CalibrationConfig(
        True,
        model,
        ((55.0, 0.0, 39.5), (0.0, 54.0, 19.5), (0.0, 0.0, 1.0)),
        (0.02, -0.01, 0.0, 0.0),
    )
    remapper = Undistorter.from_config(calibration, (40, 80))
    assert remapper is not None
    gray = np.full((40, 80), 120, dtype=np.uint8)
    result = remapper.apply(gray)
    assert result.shape == gray.shape
    assert result.dtype == gray.dtype
    assert result[20, 40] == 120
    with pytest.raises(ValueError, match="calibrated grayscale frame shape"):
        remapper.apply(gray.T)


def test_frame_quality_brightness_and_contrast() -> None:
    gray = np.zeros((8, 16), dtype=np.uint8)
    gray[:, 4::8] = 20
    dark = frame_quality(gray, min_mean=15, min_std=5)
    assert (dark.mean, dark.std, dark.ok) == (10, 10, False)
    flat = frame_quality(np.full_like(gray, 50), min_mean=15, min_std=5)
    assert (flat.mean, flat.std, flat.ok) == (50, 0, False)
    good = frame_quality(gray + 20, min_mean=15, min_std=5)
    assert (good.mean, good.std, good.ok) == (30, 10, True)
