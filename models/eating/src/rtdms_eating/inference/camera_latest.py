"""Shared single-slot capture worker for live cameras."""

import logging
from abc import abstractmethod
from threading import Event, Lock, Thread

from rtdms_eating.inference.camera_base import Camera, Frame


class LatestFrameCamera(Camera):
    def __init__(self) -> None:
        self._lock = Lock()
        self._done = Event()
        self._thread: Thread | None = None
        self._latest: Frame | None = None
        self._connected = False

    def start(self) -> None:
        if self._thread is not None:
            return
        self._done.clear()
        self._thread = Thread(target=self._work, name=type(self).__name__, daemon=True)
        self._thread.start()

    def _work(self) -> None:
        try:
            self._capture_frames()
        except Exception:
            if not self._done.is_set():
                logging.getLogger(__name__).exception("Camera capture stopped")
        finally:
            self._set_connected(False)

    @abstractmethod
    def _capture_frames(self) -> None:
        pass

    def _set_connected(self, connected: bool) -> None:
        with self._lock:
            self._connected = connected
            if not connected:
                self._latest = None

    def _publish(self, frame: Frame) -> None:
        with self._lock:
            self._latest = frame
            self._connected = True

    @property
    def is_connected(self) -> bool:
        with self._lock:
            return self._connected

    def read(self) -> Frame | None:
        with self._lock:
            frame, self._latest = self._latest, None
            return frame

    def stop(self) -> None:
        self._done.set()
        if self._thread is not None:
            self._thread.join()
            self._thread = None
