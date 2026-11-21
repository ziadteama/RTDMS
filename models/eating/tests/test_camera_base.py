from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import pytest

from rtdms_eating.inference import camera_base
from rtdms_eating.inference.camera_base import SyntheticCamera, VideoFileCamera


def test_synthetic_lifecycle_and_reproducibility(monkeypatch: pytest.MonkeyPatch) -> None:
    now = 100.0
    monkeypatch.setattr(camera_base, "perf_counter", lambda: now)
    camera = SyntheticCamera(width=32, height=16, seed=9, fps=4)
    assert not camera.is_connected
    assert camera.read() is None
    with camera as active:
        assert active is camera and camera.is_connected
        first = camera.read()
        camera.start()
        assert camera.read() is None
        now = 100.125
        assert camera.read() is None
        now = 100.25
        second = camera.read()
        assert first is not None and second is not None
        assert (first.index, second.index) == (0, 1)
        assert (first.t_capture, second.t_capture) == (100.0, 100.25)
        assert first.image.shape == (16, 32)
        assert first.image.dtype == np.uint8
        assert not np.array_equal(first.image, second.image)
    assert not camera.is_connected
    assert camera.read() is None
    with camera:
        repeated = camera.read()
        assert repeated is not None and repeated.index == 0
        np.testing.assert_array_equal(first.image, repeated.image)


def test_video_read_order_eof_and_restart(tmp_path: Path) -> None:
    path = tmp_path / "sample.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10.0, (32, 24))
    try:
        if not writer.isOpened():
            pytest.skip("OpenCV cannot encode MJPG video on this system")
        for brightness in (40, 180):
            writer.write(np.full((24, 32, 3), brightness, dtype=np.uint8))
    finally:
        writer.release()

    probe = cv2.VideoCapture(str(path))
    try:
        ok, _ = probe.read()
        if not ok:
            pytest.skip("OpenCV cannot decode its MJPG test video on this system")
    finally:
        probe.release()

    camera = VideoFileCamera(path)
    assert camera.read() is None
    with camera:
        assert camera.is_connected
        before = perf_counter()
        first = camera.read()
        second = camera.read()
        assert first is not None and second is not None
        assert (first.index, second.index) == (0, 1)
        assert before <= first.t_capture <= second.t_capture <= perf_counter()
        assert first.image.shape == second.image.shape == (24, 32, 3)
        assert np.mean(first.image) == pytest.approx(40, abs=3)
        assert np.mean(second.image) == pytest.approx(180, abs=3)
        assert camera.read() is None
        assert camera.read() is None
        assert not camera.is_connected

    with camera:
        repeated = camera.read()
        assert repeated is not None and repeated.index == 0
        np.testing.assert_array_equal(repeated.image, first.image)
    assert not camera.is_connected


def test_video_realtime_skips_late_frames(tmp_path, monkeypatch):
    path = tmp_path / "paced.avi"
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (32, 24))
    try:
        if not writer.isOpened():
            pytest.skip("OpenCV cannot encode MJPG video on this system")
        for i in range(6):
            writer.write(np.full((24, 32, 3), 30 * i, dtype=np.uint8))
    finally:
        writer.release()

    now = 100.0
    monkeypatch.setattr(camera_base, "perf_counter", lambda: now)
    with VideoFileCamera(path, realtime=True) as camera:
        first = camera.read()
        if first is None:
            pytest.skip("OpenCV cannot decode its MJPG test video on this system")
        assert first.index == 0 and first.t_capture == now
        now = 100.099
        assert camera.read() is None
        now = 100.351
        late = camera.read()
        assert late is not None and late.index == 3 and late.t_capture == now
        assert np.mean(late.image) == pytest.approx(90, abs=3)
        assert camera.read() is None
        now = 100.505
        last = camera.read()
        assert last is not None and last.index == 5 and last.t_capture == now
        assert camera.read() is None
        assert not camera.is_connected


def test_video_missing_file(tmp_path: Path) -> None:
    camera = VideoFileCamera(tmp_path / "missing.avi")
    with pytest.raises(OSError, match="could not open video file"):
        camera.start()
    assert not camera.is_connected
    assert camera.read() is None
