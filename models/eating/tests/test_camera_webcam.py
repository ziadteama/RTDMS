from threading import Event
from time import perf_counter, sleep

import numpy as np

from rtdms_eating.inference import camera_webcam


def _until(predicate):
    deadline = perf_counter() + 2
    while perf_counter() < deadline:
        if predicate():
            return
        sleep(0.001)
    raise AssertionError("capture worker did not reach expected state")


def test_latest_frame_and_reconnect(monkeypatch):
    first_batch, second_batch, fail = Event(), Event(), Event()
    release_count = 0

    class FakeCapture:
        def __init__(self, *_args):
            self.count = 0

        def isOpened(self):
            return release_count == 0

        def set(self, *_args):
            pass

        def read(self):
            if self.count == 20:
                second_batch.wait(2)
            if self.count == 30:
                fail.wait(2)
                return False, None
            self.count += 1
            return True, np.full((4, 8, 3), self.count, np.uint8)

        def release(self):
            nonlocal release_count
            release_count += 1

    monkeypatch.setattr(camera_webcam.cv2, "VideoCapture", FakeCapture)
    camera = camera_webcam.WebcamCamera(0, 8, 4, 30, failure_limit=2)
    publish = camera._publish

    def notify(frame):
        publish(frame)
        if frame.index == 19:
            first_batch.set()

    monkeypatch.setattr(camera, "_publish", notify)
    camera.start()
    thread = camera._thread
    try:
        assert first_batch.wait(2)
        assert camera.is_connected
        frame = camera.read()
        assert frame.index == 19 and frame.image[0, 0, 0] == 20
        assert camera.read() is None
        second_batch.set()
        _until(lambda: camera._latest is not None and camera._latest.index == 29)
        assert camera.read().index == 29
        assert camera.read() is None
        fail.set()
        _until(lambda: not camera.is_connected)
        _until(lambda: release_count >= 2)
    finally:
        second_batch.set()
        fail.set()
        camera.stop()
    assert not thread.is_alive()
    assert release_count >= 2
