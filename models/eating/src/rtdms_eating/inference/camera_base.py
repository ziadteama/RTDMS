"""Capture interface and pull-based sources for replay and dry runs."""

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from time import monotonic
from types import TracebackType
from typing import Self

import cv2
import numpy as np

from rtdms_eating.datasets.preprocessing import Image


@dataclass(frozen=True)
class Frame:
    image: Image
    t_capture: float
    index: int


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
    """Decode one frame per read, in file order, with no background queue."""

    def __init__(self, path: str | Path) -> None:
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
        self._capture = capture
        self._index = 0

    def read(self) -> Frame | None:
        if self._capture is None:
            return None
        ok, image = self._capture.read()
        if not ok:
            self.stop()
            return None
        frame = Frame(image, monotonic(), self._index)
        self._index += 1
        return frame

    def stop(self) -> None:
        if self._capture is not None:
            self._capture.release()
            self._capture = None

    @property
    def is_connected(self) -> bool:
        return self._capture is not None and self._capture.isOpened()


class SyntheticCamera(Camera):
    """Generate reproducible grayscale frames on demand."""

    def __init__(self, width: int = 1280, height: int = 720, seed: int = 0) -> None:
        if width <= 0 or height <= 0:
            raise ValueError("synthetic frame dimensions must be positive")
        self._shape = (height, width)
        self._seed = seed
        self._rng: np.random.Generator | None = None
        self._index = 0

    def start(self) -> None:
        if self._rng is None:
            self._rng = np.random.default_rng(self._seed)
            self._index = 0

    def read(self) -> Frame | None:
        if self._rng is None:
            return None
        image = self._rng.integers(0, 256, size=self._shape, dtype=np.uint8)
        frame = Frame(image, monotonic(), self._index)
        self._index += 1
        return frame

    def stop(self) -> None:
        self._rng = None

    @property
    def is_connected(self) -> bool:
        return self._rng is not None
