"""Shared grayscale, driver crop and input tensor transforms."""

from dataclasses import dataclass
from math import ceil, floor, isclose, isfinite
from typing import TYPE_CHECKING, Literal

import cv2
import numpy as np
from numpy.typing import NDArray

if TYPE_CHECKING:
    from rtdms_eating.config import CalibrationConfig

Image = NDArray[np.uint8]
Tensor = NDArray[np.float32]
PixelBox = tuple[int, int, int, int]
Channels = tuple[float, float, float]
NIR_WEIGHTS: Channels = (0.05, 0.25, 0.70)


@dataclass(frozen=True)
class RoiConfig:
    mode: Literal["static", "full"]
    box: tuple[float, float, float, float]
    margin: float = 0.10
    square: bool = True
    rhd: bool = False


@dataclass(frozen=True)
class FrameQuality:
    mean: float
    std: float
    ok: bool


def to_gray(frame: Image) -> Image:
    if frame.dtype != np.uint8 or frame.ndim not in (2, 3) or not frame.size:
        raise ValueError("expected a non-empty uint8 grayscale, BGR or BGRA frame")
    if frame.ndim == 2:
        return frame
    match frame.shape[2]:
        case 1:
            return frame[..., 0]
        case 3:
            return cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        case 4:
            return cv2.cvtColor(frame, cv2.COLOR_BGRA2GRAY)
        case _:
            raise ValueError("expected 1, 3 or 4 channels")


def validate_nir_weights(weights: Channels) -> None:
    if (
        len(weights) != 3
        or any(not isfinite(weight) or weight < 0 for weight in weights)
        or not isclose(sum(weights), 1.0, abs_tol=1e-6)
    ):
        raise ValueError("expected three nonnegative BGR weights summing to 1")


def rgb_to_nir_gray(bgr: Image, weights: Channels = NIR_WEIGHTS) -> Image:
    """Convert OpenCV BGR (or BGRA) to red-weighted grayscale."""
    validate_nir_weights(weights)
    if bgr.ndim != 3 or bgr.shape[2] not in (3, 4):
        return to_gray(bgr)
    if bgr.dtype != np.uint8 or not bgr.size:
        raise ValueError("expected a non-empty uint8 color frame")
    return cv2.transform(bgr[..., :3], np.asarray([weights], dtype=np.float64))


def _fit_axis(start: int, length: int, limit: int) -> tuple[int, int]:
    length = min(length, limit)
    start = min(max(start, 0), limit - length)
    return start, start + length


def compute_roi(frame_hw: tuple[int, int], roi_cfg: RoiConfig) -> PixelBox:
    height, width = frame_hw
    if height <= 0 or width <= 0:
        raise ValueError("frame dimensions must be positive")
    if roi_cfg.mode == "full":
        return 0, 0, width, height

    x0, y0, x1, y1 = roi_cfg.box
    if roi_cfg.rhd:
        x0, x1 = 1 - x1, 1 - x0
    dx = (x1 - x0) * roi_cfg.margin
    dy = (y1 - y0) * roi_cfg.margin
    left = floor((x0 - dx) * width)
    right = ceil((x1 + dx) * width)
    top = floor((y0 - dy) * height)
    bottom = ceil((y1 + dy) * height)
    crop_width, crop_height = right - left, bottom - top
    if roi_cfg.square:
        side = max(crop_width, crop_height)
        left -= (side - crop_width) // 2
        top -= (side - crop_height) // 2
        crop_width = crop_height = side

    left, right = _fit_axis(left, crop_width, width)
    top, bottom = _fit_axis(top, crop_height, height)
    return left, top, right, bottom


def crop_and_resize(gray: Image, box: PixelBox, size: int = 224, letterbox: bool = False) -> Image:
    x0, y0, x1, y1 = box
    height, width = gray.shape
    if size <= 0 or not (0 <= x0 < x1 <= width and 0 <= y0 < y1 <= height):
        raise ValueError("expected a positive output size and a non-empty crop inside the image")
    crop = gray[y0:y1, x0:x1]
    if not letterbox:
        return cv2.resize(crop, (size, size), interpolation=cv2.INTER_AREA)

    height, width = crop.shape
    scale = size / max(height, width)
    out_h, out_w = max(1, round(height * scale)), max(1, round(width * scale))
    resized = cv2.resize(crop, (out_w, out_h), interpolation=cv2.INTER_AREA)
    result = np.zeros((size, size), dtype=np.uint8)
    top, left = (size - out_h) // 2, (size - out_w) // 2
    result[top : top + out_h, left : left + out_w] = resized
    return result


def normalize(img_u8: Image, mean: Channels, std: Channels) -> Tensor:
    gray = img_u8.astype(np.float32)
    gray /= np.float32(255)
    mean_chw = np.asarray(mean, dtype=np.float32)[:, None, None]
    std_chw = np.asarray(std, dtype=np.float32)[:, None, None]
    tensor = gray[None, ...] - mean_chw
    tensor /= std_chw
    return tensor


class Undistorter:
    """Remap a calibrated frame size using maps computed at construction."""

    def __init__(self, calibration: "CalibrationConfig", frame_hw: tuple[int, int]) -> None:
        if not calibration.enabled or calibration.K is None or calibration.D is None:
            raise ValueError("undistortion requires enabled calibration with K and D")
        height, width = frame_hw
        if height <= 0 or width <= 0:
            raise ValueError("calibration frame dimensions must be positive")
        self._frame_hw = frame_hw
        matrix = np.asarray(calibration.K, dtype=np.float64)
        distortion = np.asarray(calibration.D, dtype=np.float64)
        build = (
            cv2.fisheye.initUndistortRectifyMap
            if calibration.model == "fisheye"
            else cv2.initUndistortRectifyMap
        )
        self._map1, self._map2 = build(
            matrix, distortion, np.eye(3), matrix, (width, height), cv2.CV_16SC2
        )

    @classmethod
    def from_config(
        cls, calibration: "CalibrationConfig | None", frame_hw: tuple[int, int]
    ) -> "Undistorter | None":
        if calibration is None or not calibration.enabled:
            return None
        return cls(calibration, frame_hw)

    def apply(self, gray: Image) -> Image:
        if gray.shape != self._frame_hw:
            raise ValueError(f"expected calibrated grayscale frame shape {self._frame_hw}")
        return cv2.remap(gray, self._map1, self._map2, cv2.INTER_LINEAR)


def preprocess(
    frame: Image,
    roi_cfg: RoiConfig,
    size: int,
    mean: Channels,
    std: Channels,
    undistorter: Undistorter | None = None,
) -> tuple[Tensor, PixelBox]:
    gray = to_gray(frame)
    if undistorter is not None:
        gray = undistorter.apply(gray)
    box = compute_roi(gray.shape, roi_cfg)
    resized = crop_and_resize(gray, box, size, letterbox=roi_cfg.mode == "full")
    return normalize(resized, mean, std), box


def frame_quality(gray: Image, min_mean: float, min_std: float) -> FrameQuality:
    sample = gray[::4, ::4]
    mean, std = float(sample.mean()), float(sample.std())
    return FrameQuality(mean, std, mean >= min_mean and std >= min_std)
