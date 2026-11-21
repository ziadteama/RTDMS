"""Picamera2 CSI capture using the YUV420 luma plane for grayscale."""

import time
from concurrent.futures import CancelledError
from typing import Any

from rtdms_eating.inference.camera_base import Frame
from rtdms_eating.inference.camera_latest import LatestFrameCamera


def _boottime_ns() -> int | None:
    clock = getattr(time, "CLOCK_BOOTTIME", None)
    if clock is None:
        return None
    try:
        return time.clock_gettime_ns(clock)
    except OSError:
        return None


class Picamera2Camera(LatestFrameCamera):
    def __init__(
        self,
        width: int,
        height: int,
        fps: float,
        picamera2_controls: dict[str, Any] | None = None,
        camera_num: int = 0,
    ) -> None:
        super().__init__()
        self.width, self.height = width, height
        self.controls = {"FrameRate": fps, **(picamera2_controls or {})}
        self.camera_num = camera_num
        self._camera: Any = None

    def start(self) -> None:
        if self._camera is not None:
            return
        try:
            from picamera2 import Picamera2
        except ImportError as exc:
            raise RuntimeError(
                "Picamera2 is unavailable. Run sudo apt install python3-picamera2 "
                "and use a venv created with --system-site-packages."
            ) from exc
        camera = Picamera2(self.camera_num)
        try:
            configuration = camera.create_video_configuration(
                main={"size": (self.width, self.height), "format": "YUV420"},
                buffer_count=3,
                queue=False,
                controls=self.controls,
            )
            camera.configure(configuration)
            camera.start()
        except BaseException:
            camera.close()
            raise
        self._camera = camera
        super().start()

    def _capture_frames(self) -> None:
        index = 0
        while not self._done.is_set():
            job = self._camera.capture_request(wait=False)
            while True:
                try:
                    request = self._camera.wait(job, timeout=0.1)
                    break
                except TimeoutError:
                    if self._done.is_set():
                        # Remove the pending job before scheduling camera.stop().
                        self._camera.cancel_all_and_flush()
                        try:
                            request = self._camera.wait(job)
                        except CancelledError:
                            return
                        break
            captured = time.perf_counter()
            try:
                boottime_ns = _boottime_ns()
                sensor_ns = request.get_metadata().get("SensorTimestamp")
                latency = None
                if (
                    boottime_ns is not None
                    and isinstance(sensor_ns, int)
                    and 0 < sensor_ns <= boottime_ns
                ):
                    latency = (boottime_ns - sensor_ns) / 1e6
                # make_array owns its data independently of the request.
                gray = request.make_array("main")[: self.height, : self.width]
            finally:
                request.release()
            self._publish(Frame(gray, captured, index, latency))
            index += 1

    def stop(self) -> None:
        self._done.set()
        if self._camera is not None:
            try:
                super().stop()
            finally:
                try:
                    self._camera.stop()
                finally:
                    self._camera.close()
                    self._camera = None
