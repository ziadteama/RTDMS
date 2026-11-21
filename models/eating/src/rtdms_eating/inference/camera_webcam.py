"""OpenCV webcam acquisition with reconnect and latest-frame delivery."""

import logging
import sys
from time import perf_counter

import cv2

from rtdms_eating.inference.camera_base import Frame
from rtdms_eating.inference.camera_latest import LatestFrameCamera

LOG = logging.getLogger(__name__)


class WebcamCamera(LatestFrameCamera):
    def __init__(
        self,
        index: int,
        width: int,
        height: int,
        fps: float,
        backend: int | None = None,
        mjpg: bool = False,
        failure_limit: int = 5,
    ) -> None:
        super().__init__()
        if failure_limit < 1:
            raise ValueError("failure_limit must be positive")
        self.index, self.width, self.height, self.fps = index, width, height, fps
        self.backend = (
            backend
            if backend is not None
            else (cv2.CAP_DSHOW if sys.platform == "win32" else cv2.CAP_ANY)
        )
        self.mjpg = mjpg
        self.failure_limit = failure_limit

    def _capture_frames(self) -> None:
        index, backoff = 0, 0.25
        while not self._done.is_set():
            capture = None
            try:
                capture = cv2.VideoCapture(self.index, self.backend)
                if capture.isOpened():
                    if self.mjpg:
                        capture.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
                    capture.set(cv2.CAP_PROP_FRAME_WIDTH, self.width)
                    capture.set(cv2.CAP_PROP_FRAME_HEIGHT, self.height)
                    capture.set(cv2.CAP_PROP_FPS, self.fps)
                    failures = 0
                    while not self._done.is_set() and failures < self.failure_limit:
                        ok, image = capture.read()
                        if ok:
                            captured = perf_counter()
                            self._publish(Frame(image, captured, index))
                            index += 1
                            failures, backoff = 0, 0.25
                        else:
                            failures += 1
                            self._done.wait(0.01)
            except cv2.error as exc:
                LOG.warning("Webcam %s capture failed: %s", self.index, exc)
            finally:
                self._set_connected(False)
                if capture is not None:
                    capture.release()
            if not self._done.is_set():
                LOG.warning("Webcam %s disconnected, retrying in %.2f s", self.index, backoff)
                self._done.wait(backoff)
                backoff = min(backoff * 2, 4.0)
