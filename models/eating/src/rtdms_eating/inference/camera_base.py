"""Capture interface and pull-based sources for replay and dry runs."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from math import isfinite
from pathlib import Path
from time import perf_counter
from types import TracebackType
from typing import Self

import cv2
import numpy as np

from rtdms_eating.datasets.preprocessing import Image


@dataclass(frozen=True)
class Frame:
    """Captured image with a host timestamp from time.perf_counter()."""

    image: Image
    t_capture: float
    index: int
    capture_latency_ms: float | None = None


class Camera(ABC):
    @abstractmethod
    def start(self) -> None:
        """Start acquiring frames."""

    @abstractmethod
    def read(self) -> Frame | None:
        """Return the latest available frame, or None when no frame is available."""

    @abstractmethod
    def stop(self) -> None:
        """Release capture resources."""

    @property
    @abstractmethod
    def is_connected(self) -> bool:
        """Whether the source is active and can still provide frames."""

    def __enter__(self) -> Self:
        self.start()
        return self

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: TracebackType | None,
    ) -> None:
        self.stop()


class VideoFileCamera(Camera):
    """Decode on demand, optionally returning the latest due frame on the video clock."""

    def __init__(self, path: str | Path, realtime: bool = False) -> None:
        self._realtime = realtime
        self._fps = self._started = 0.0
        self._video_origin = self._video_time = 0.0
        self._grabbed = False
        self._path = Path(path)
        self._capture: cv2.VideoCapture | None = None
        self._index = 0

    def start(self) -> None:
        if self._capture is not None:
            return
        capture = cv2.VideoCapture(str(self._path))
        if not capture.isOpened():
            capture.release()
            raise OSError(f"could not open video file: {self._path}")
        if self._realtime:
            self._fps = capture.get(cv2.CAP_PROP_FPS)
            if not isfinite(self._fps) or self._fps <= 0:
                capture.release()
                raise ValueError(f"{self._path}: positive FPS required for realtime replay")
        self._capture = capture
        self._index = 0
        self._started = perf_counter()
        self._grabbed = False

    def read(self) -> Frame | None:
        if self._capture is None:
            return None
        if not self._realtime:
            ok, image = self._capture.read()
            if not ok:
                self.stop()
                return None
            self._index += 1
            return Frame(image, perf_counter(), self._index - 1)

        latest = None
        while True:
            if not self._grabbed:
                # Keep only the decoder's current grab to inspect its time before retrieving.
                if not self._capture.grab():
                    self.stop()
                    break
                stamp = self._capture.get(cv2.CAP_PROP_POS_MSEC) / 1000
                if self._index == 0:
                    self._video_origin = stamp if isfinite(stamp) else 0.0
                    self._video_time = 0.0
                elif isfinite(stamp) and stamp - self._video_origin > self._video_time:
                    self._video_time = stamp - self._video_origin
                else:
                    # Some OpenCV backends provide FPS but no position timestamps.
                    self._video_time += 1 / self._fps
                self._grabbed = True
            if self._started + self._video_time > perf_counter():
                break
            ok, image = self._capture.retrieve()
            if not ok:
                self.stop()
                break
            latest = image
            self._index += 1
            self._grabbed = False
        if latest is None:
            return None
        return Frame(latest, perf_counter(), self._index - 1)

    def stop(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    @property
    def is_connected(self) -> bool:
        return self._capture is not None and self._capture.isOpened()


class SyntheticCamera(Camera):
    """Generate reproducible grayscale frames on demand, at most once per interval."""

    def __init__(
        self, width: int = 1280, height: int = 720, seed: int = 0, *, fps: float = 30
    ) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("synthetic frame dimensions must be positive")
        if not isfinite(fps) or fps <= 0:
            raise ValueError("synthetic fps must be finite and positive")
        self._shape = (height, width)
        self._seed = seed
        self._interval = 1 / fps
        self._next_capture = float("-inf")
        self._rng: np.random.Generator | None = None
        self._index = 0

    def start(self) -> None:
        if self._rng is None:
            self._rng = np.random.default_rng(self._seed)
            self._index = 0
            self._next_capture = float("-inf")

    def read(self) -> Frame | None:
        if self._rng is None or perf_counter() < self._next_capture:
            return None
        image = self._rng.integers(0, 256, size=self._shape, dtype=np.uint8)
        frame = Frame(image, perf_counter(), self._index)
        self._next_capture = frame.t_capture + self._interval
        self._index += 1
        return frame

    def stop(self) -> None:
        self._rng = None

    @property
    def is_connected(self) -> bool:
        return self._rng is not None
