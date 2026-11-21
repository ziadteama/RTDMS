import importlib
import sys
from concurrent.futures import CancelledError
from threading import Event
from types import SimpleNamespace

import numpy as np
import pytest


def test_lazy_picamera2(monkeypatch):
    monkeypatch.setitem(sys.modules, "picamera2", None)
    module = importlib.import_module("rtdms_eating.inference.camera_pi")
    with pytest.raises(RuntimeError, match="apt install python3-picamera2"):
        module.Picamera2Camera(8, 4, 30).start()


@pytest.mark.parametrize("timestamp,expected", [(None, None), (9_000_000, 1.0)])
def test_luma_latency_and_release(monkeypatch, timestamp, expected):
    from rtdms_eating.inference import camera_pi

    published = Event()
    released = []
    operations = []
    settings = {}
    monkeypatch.setattr(camera_pi.time, "CLOCK_BOOTTIME", 7, raising=False)
    monkeypatch.setattr(
        camera_pi.time, "clock_gettime_ns", lambda _clock: 10_000_000, raising=False
    )

    class Request:
        def get_metadata(self):
            return {} if timestamp is None else {"SensorTimestamp": timestamp}

        def make_array(self, stream):
            assert stream == "main"
            array = np.full((6, 12), 42, np.uint8)
            array[4:] = 200
            return array

        def release(self):
            released.append(self)

    class Picamera2:
        def __init__(self, index):
            assert index == 2
            self.sent = False
            self.cancelled = Event()

        def create_video_configuration(self, **kwargs):
            settings.update(kwargs)
            return kwargs

        def configure(self, config):
            assert config == settings

        def start(self):
            operations.append("start")

        def capture_request(self, wait):
            assert wait is False
            if self.sent:
                return None
            self.sent = True
            return Request()

        def wait(self, job, timeout=None):
            if job is not None:
                return job
            if self.cancelled.wait(timeout):
                raise CancelledError
            raise TimeoutError

        def cancel_all_and_flush(self):
            self.cancelled.set()

        def stop(self):
            operations.append("stop")

        def close(self):
            operations.append("close")

    monkeypatch.setitem(sys.modules, "picamera2", SimpleNamespace(Picamera2=Picamera2))
    camera = camera_pi.Picamera2Camera(8, 4, 30, {"ExposureTime": 5000}, camera_num=2)
    publish = camera._publish

    def notify(frame):
        publish(frame)
        published.set()

    monkeypatch.setattr(camera, "_publish", notify)
    camera.start()
    try:
        assert published.wait(2)
        frame = camera.read()
        assert frame is not None
        assert frame.image.shape == (4, 8) and np.all(frame.image == 42)
        assert frame.capture_latency_ms == expected
        assert camera.read() is None
    finally:
        camera.stop()
    assert len(released) == 1
    assert operations == ["start", "stop", "close"]
    assert settings == {
        "main": {"size": (8, 4), "format": "YUV420"},
        "buffer_count": 3,
        "queue": False,
        "controls": {"FrameRate": 30, "ExposureTime": 5000},
    }
