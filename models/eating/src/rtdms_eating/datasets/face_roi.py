"""Calibrate a fixed driver crop from frontal face detections."""

from collections.abc import Callable, Iterable, Iterator
from contextlib import closing, contextmanager
from dataclasses import dataclass
from math import ceil, floor, isfinite
from pathlib import Path

import cv2
import numpy as np

from rtdms_eating.datasets.preprocessing import Image, PixelBox, to_gray

Box = tuple[float, float, float, float]
Face = tuple[int, int, int, int]  # x, y, width, height in full-frame pixels
Detector = Callable[[Image], list[Face]]
DEFAULT_MODEL_PATH = Path(__file__).resolve().parents[4] / "face/models/face_landmarker.task"


@dataclass(frozen=True)
class FaceRoiParams:
    sample_frames: int = 40
    k_side: float = 2.8
    k_top: float = 0.6
    min_detections: int = 8
    search_box: Box = (0.30, 0.10, 0.95, 1.00)
    max_spread: float = 0.5
    cascade_path: Path | None = None
    backend: str = "mediapipe"
    model_path: Path = DEFAULT_MODEL_PATH
    tile_px: int = 640


@dataclass(frozen=True)
class FaceRoiResult:
    box_norm: Box | None
    n_frames: int
    n_detections: int
    median_face: Box | None  # x, y, width, height in full-frame pixels
    spread: tuple[float, float, float, float] | None  # cx, cy, width, height IQR / median h
    ok: bool
    reason: str
    frame_hw: tuple[int, int] | None


def _downscale(gray: Image) -> Image:
    height, width = gray.shape
    scale = min(1.0, 640 / max(height, width))
    w, h = max(1, round(width * scale)), max(1, round(height * scale))
    return cv2.resize(gray, (w, h), interpolation=cv2.INTER_AREA) if scale < 1 else gray


def detect_faces(gray: Image, detector: cv2.CascadeClassifier) -> list[Face]:
    height, width = gray.shape
    small = _downscale(gray)
    h, w = small.shape
    minimum = max(24, round(0.05 * min(w, h)))
    boxes = detector.detectMultiScale(
        small, scaleFactor=1.1, minNeighbors=5, minSize=(minimum, minimum)
    )
    return [
        (round(x * width / w), round(y * height / h), round(fw * width / w), round(fh * height / h))
        for x, y, fw, fh in boxes
    ]


def haar_detector(path: Path | None = None) -> Detector:
    if path is None or not path.is_file():
        raise OSError(f"cascade_path must point to an existing Haar cascade file (got {path})")
    cascade = cv2.CascadeClassifier(str(path))
    if cascade.empty():
        raise OSError(f"Cannot load Haar cascade at {path}")
    return lambda gray: detect_faces(gray, cascade)


def search_tiles(frame_hw: tuple[int, int], search_box: Box, tile_px: int) -> list[PixelBox]:
    """Use a whole-frame tile when it fits, otherwise cover the search area with squares."""
    height, width = frame_hw
    if max(height, width) <= tile_px and search_box == (0.0, 0.0, 1.0, 1.0):
        return [(0, 0, width, height)]
    side = min(tile_px, height, width)
    max_step = max(1, side * 65 // 100)
    x0, y0, x1, y1 = search_box

    def starts(low: float, high: float, limit: int) -> list[int]:
        first, last = floor(low * limit), ceil(high * limit)
        if last - first <= side:
            return [min(max((first + last - side) // 2, 0), limit - side)]
        span = last - first - side
        steps = ceil(span / max_step)
        return [first + i * span // steps for i in range(steps + 1)]

    return [
        (x, y, x + side, y + side) for y in starts(y0, y1, height) for x in starts(x0, x1, width)
    ]


def _iou(first: Face, second: Face) -> float:
    x, y, w, h = first
    sx, sy, sw, sh = second
    intersection = max(0, min(x + w, sx + sw) - max(x, sx)) * max(
        0, min(y + h, sy + sh) - max(y, sy)
    )
    return intersection / (w * h + sw * sh - intersection)


def merge_tile_faces(faces: Iterable[Face]) -> list[Face]:
    valid = (face for face in faces if face[2] > 0 and face[3] > 0)
    kept: list[Face] = []
    for face in sorted(valid, key=lambda box: box[2] * box[3], reverse=True):
        if all(_iou(face, other) <= 0.3 for other in kept):
            kept.append(face)
    return kept


def detect_tiled_faces(
    gray: Image, search_box: Box, tile_px: int, detect_tile: Detector
) -> list[Face]:
    return merge_tile_faces(
        (left + x, top + y, w, h)
        for left, top, right, bottom in search_tiles(gray.shape, search_box, tile_px)
        for x, y, w, h in detect_tile(gray[top:bottom, left:right])
    )


class MediaPipeDetector:
    def __init__(self, model_path: Path) -> None:
        if not model_path.is_file():
            raise OSError(f"model_path must point to an existing FaceLandmarker file: {model_path}")
        try:
            import mediapipe as mp
            from mediapipe.tasks.python import BaseOptions, vision
        except ImportError as exc:
            raise RuntimeError("The mediapipe backend requires MediaPipe Tasks") from exc

        self._mp = mp
        options = vision.FaceLandmarkerOptions(
            base_options=BaseOptions(model_asset_path=str(model_path)),
            running_mode=vision.RunningMode.IMAGE,
            num_faces=3,
        )
        self._landmarker = vision.FaceLandmarker.create_from_options(options)

    def __call__(self, gray: Image) -> list[Face]:
        height, width = gray.shape
        rgb = cv2.cvtColor(gray, cv2.COLOR_GRAY2RGB)
        image = self._mp.Image(image_format=self._mp.ImageFormat.SRGB, data=rgb)
        boxes = []
        for landmarks in self._landmarker.detect(image).face_landmarks:
            xs = [point.x for point in landmarks]
            ys = [point.y for point in landmarks]
            x0, x1 = round(min(xs) * width), round(max(xs) * width)
            y0, y1 = round(min(ys) * height), round(max(ys) * height)
            boxes.append((x0, y0, x1 - x0, y1 - y0))
        return boxes

    def close(self) -> None:
        self._landmarker.close()


@contextmanager
def open_face_detector(params: FaceRoiParams) -> Iterator[Detector]:
    if params.backend == "haar":
        yield haar_detector(params.cascade_path)
    elif params.backend == "mediapipe":
        with closing(MediaPipeDetector(params.model_path)) as detector:
            yield lambda gray: detect_tiled_faces(gray, params.search_box, params.tile_px, detector)
    else:
        raise ValueError(f"Unknown face detector backend: {params.backend}")


def sample_video(path: Path, count: int) -> Iterator[Image]:
    """Walk in frame order, retrieving only evenly spaced calibration samples."""
    cap = cv2.VideoCapture(str(path))
    try:
        if not cap.isOpened():
            return
        total = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not isfinite(total) or total < 1:
            return
        length = int(total)
        indices = iter(np.linspace(0, length - 1, min(count, length), dtype=int))
        previous = -1
        for index in indices:
            for _ in range(previous, index):
                if not cap.grab():
                    return
            previous = index
            ok, frame = cap.retrieve()
            if ok and frame is not None:
                yield to_gray(frame)
    finally:
        cap.release()


def calibrate_face_roi(
    frames: Iterable[Image], params: FaceRoiParams, detector: Detector | None = None
) -> FaceRoiResult:
    if detector is None:
        with open_face_detector(params) as opened_detector:
            return _calibrate_face_roi(frames, params, opened_detector)
    return _calibrate_face_roi(frames, params, detector)


def _calibrate_face_roi(
    frames: Iterable[Image], params: FaceRoiParams, detector: Detector
) -> FaceRoiResult:
    frame_hw = None
    faces = []
    n_frames = 0
    x0, y0, x1, y1 = params.search_box
    for n_frames, gray in enumerate(frames, 1):
        if frame_hw is not None and gray.shape != frame_hw:
            return FaceRoiResult(
                None, n_frames, len(faces), None, None, False, "frame_size_changed", frame_hw
            )
        frame_hw = height, width = gray.shape
        candidates = []
        for x, y, w, h in detector(gray):
            cx, cy = x + w / 2, y + h / 2
            if w > 0 and h > 0 and x0 <= cx / width <= x1 and y0 <= cy / height <= y1:
                candidates.append((cx, cy, w, h))
        if candidates:
            faces.append(max(candidates, key=lambda face: face[2] * face[3]))

    n_detections = len(faces)
    median_face = spread = box = None
    reason = "too_few_detections"
    if faces:
        cx, cy, fw, fh = map(float, np.median(faces, axis=0))
        median_face = cx - fw / 2, cy - fh / 2, fw, fh
        q1, q3 = np.percentile(faces, [25, 75], axis=0)
        spread = tuple(map(float, (q3 - q1) / fh))
        if n_detections >= params.min_detections:
            reason = "face_spread"
            if max(spread) <= params.max_spread:
                height, width = frame_hw
                side = min(params.k_side * fh, width, height)
                left = min(max(cx - side / 2, 0), width - side)
                top = min(max(cy - (0.5 + params.k_top) * fh, 0), height - side)
                box = left / width, top / height, (left + side) / width, (top + side) / height
                reason = "ok"
    return FaceRoiResult(
        box, n_frames, n_detections, median_face, spread, box is not None, reason, frame_hw
    )
