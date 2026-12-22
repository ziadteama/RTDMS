"""FR-CLP-1. Camera JPEGs for incident clips, at a bounded rate, off the detection thread."""

from __future__ import annotations

import logging
import os
import threading
from collections.abc import Callable
from typing import Any

from .ring import Entry, FrameRing

# Same size and quality as the MJPEG view (stream.py defaults), so both sources mix in one clip.
MAX_WIDTH = 640
JPEG_QUALITY = 70


def encode_view(view: Any) -> bytes | None:
    """Driver view (gray or BGR array) -> JPEG. OpenCV comes with the vision stack."""
    import cv2

    height, width = view.shape[:2]
    if width > MAX_WIDTH:
        size = (MAX_WIDTH, round(height * MAX_WIDTH / width))
        view = cv2.resize(view, size, interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", view, [cv2.IMWRITE_JPEG_QUALITY, JPEG_QUALITY])
    return buf.tobytes() if ok else None


class ClipRecorder:
    """The pipeline thread only hands over references; encoding runs on a niced thread.

    The frame ring is timed by Pi monotonic capture time only (t_wall stays 0), so a system
    clock step cannot empty it. The ring's byte cap bounds memory.
    """

    def __init__(
        self,
        fps: float = 10.0,
        seconds: float = 27.0,  # the 25 s incident window plus a margin for a late timer
        encode: Callable[[Any], bytes | None] = encode_view,
    ) -> None:
        self.fps = float(fps)
        self.ring = FrameRing(seconds=seconds, fps=0.0)  # rate is limited here, not in the ring
        self._encode = encode
        self._cond = threading.Condition()
        self._pending: tuple[Any, float] | None = None
        self._next = float("-inf")
        self._last = float("-inf")
        self._generation = 0
        self._thread: threading.Thread | None = None
        self._closed = False

    def _due(self, t: float) -> bool:
        """Call with the lock held. 5 ms of tolerance for capture jitter."""
        if t <= self._last or t < self._next - 0.005:  # a repeated frame is a stalled camera
            return False
        period = 1.0 / self.fps
        self._last = t
        # Keep a steady schedule; after a gap, restart it from this frame.
        self._next = self._next + period if t - self._next < period / 2 else t + period
        return True

    def offer_view(self, view: Any, t: float) -> None:
        """A raw view to encode later. Never blocks on encoding; only the latest one waits."""
        with self._cond:
            if self._closed or not self._due(t):
                return
            self._pending = (view, t)
            if self._thread is None:
                self._thread = threading.Thread(target=self._run, daemon=True, name="clip-jpeg")
                self._thread.start()
            self._cond.notify()

    def offer_jpeg(self, jpeg: bytes, t: float) -> None:
        """A JPEG the MJPEG view already encoded: stored as is."""
        with self._cond:
            if not self._closed and self._due(t):
                self._push(jpeg, t)

    def _push(self, jpeg: bytes, t: float) -> None:
        self.ring.push(Entry(t_mono=t, t_wall=0.0, jpeg=jpeg, status={}, alert={}))

    def clear(self) -> None:
        """Ownership reset: drop stored, waiting and in-flight frames."""
        with self._cond:
            self._generation += 1
            self._pending = None
            self.ring.clear()

    def close(self) -> None:
        with self._cond:
            self._closed = True
            self._pending = None
            self._cond.notify_all()
            thread = self._thread
        if thread is not None:
            thread.join(timeout=2)

    def _run(self) -> None:
        try:  # Linux niceness is per thread: detection and the buzzer come first
            os.setpriority(os.PRIO_PROCESS, threading.get_native_id(), 10)
        except (AttributeError, OSError):
            pass
        failed = False
        while True:
            with self._cond:
                self._cond.wait_for(lambda: self._closed or self._pending is not None)
                if self._closed or self._pending is None:
                    return
                (view, t), self._pending = self._pending, None
                generation = self._generation
            try:
                jpeg = self._encode(view)
            except Exception:
                jpeg = None
                if not failed:  # once: this would otherwise repeat at the clip rate
                    failed = True
                    logging.getLogger(__name__).exception("Clip frame encoding failed")
            with self._cond:
                if jpeg is not None and generation == self._generation and not self._closed:
                    self._push(jpeg, t)
