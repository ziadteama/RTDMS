"""Synthetic checks for the offline YuNet face-availability proxy."""

import hashlib
import io
import sys
import zipfile
from pathlib import Path

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_yunet as yunet  # noqa: E402


def face(
    x=40,
    y=30,
    w=80,
    h=90,
    score=0.9,
    landmarks=None,
):
    if landmarks is None:
        landmarks = [50, 55, 100, 55, 75, 80, 58, 100, 95, 100]
    return np.array([[x, y, w, h, *landmarks, score]], dtype=np.float32)


def grey():
    return np.full((192, 256), 40, np.uint8)


class FakeNet:
    def __init__(self, faces):
        self.faces = faces
        self.seen = None

    def detect(self, image):
        self.seen = image
        return 1, self.faces


def test_valid_one_credible_face():
    assert yunet.valid(face())
    assert not yunet.valid(None)
    assert not yunet.valid(np.zeros((0, 15), np.float32))
    assert not yunet.valid(np.vstack([face(), face(x=140)]))
    bad = face()
    bad[0, 4] = np.nan
    assert not yunet.valid(bad)
    assert not yunet.valid(face(score=0.59))
    assert not yunet.valid(face(x=-1))
    assert not yunet.valid(face(x=200, w=80))
    edge = face(landmarks=[1, 55, 100, 55, 75, 80, 58, 100, 95, 100])
    assert not yunet.valid(edge)
    narrow = face(landmarks=[70, 55, 78, 55, 74, 80, 71, 100, 77, 100])
    assert not yunet.valid(narrow)


def test_detect_converts_grey_to_bgr():
    net = FakeNet(face())
    frame = grey()
    frame[10, 20] = 200
    got = yunet.detect(net, frame)
    assert np.array_equal(got, face())
    assert net.seen.shape == (192, 256, 3)
    assert net.seen[10, 20].tolist() == [200, 200, 200]
    assert yunet.detect(net, frame.astype(np.float32)) is None
    assert yunet.detect(net, np.zeros((180, 256), np.uint8)) is None


def test_checksum_and_cpu_one_thread(tmp_path, monkeypatch):
    blob = b"not-yunet"
    path = tmp_path / "yunet.onnx"
    path.write_bytes(blob)
    monkeypatch.setattr(yunet, "OUT", tmp_path)
    with pytest.raises(ValueError, match="checksum"):
        yunet.detector()
    digest = hashlib.sha256(blob).hexdigest()
    monkeypatch.setattr(yunet, "DIGEST", digest)
    seen = {}

    def create(*args):
        seen["args"] = args
        seen["threads"] = cv2.getNumThreads()
        return object()

    monkeypatch.setattr(cv2.FaceDetectorYN, "create", create)
    assert yunet.detector() is not None
    assert seen["threads"] == 1
    assert seen["args"][0] == str(path)
    assert seen["args"][2] == (256, 192)
    assert seen["args"][3] == 0.6
    assert seen["args"][6] == cv2.dnn.DNN_BACKEND_OPENCV
    assert seen["args"][7] == cv2.dnn.DNN_TARGET_CPU


def save_mask(path, time, valid, name, backend):
    arrays = {
        "time": np.asarray(time),
        "valid": np.asarray(valid),
        "file": np.asarray(name),
        "backend": np.asarray(backend),
    }
    with path.open("wb") as f, zipfile.ZipFile(f, "w") as archive:
        for key, value in arrays.items():
            buf = io.BytesIO()
            np.lib.format.write_array(buf, value, allow_pickle=False)
            archive.writestr(f"{key}.npy", buf.getvalue())


def test_process_reuses_stream_and_refuses_other_backend(tmp_path, monkeypatch):
    monkeypatch.setattr(yunet, "OUT", tmp_path)
    video = {"file": "clip.MP4"}
    path = tmp_path / "val-mask-0.npz"
    save_mask(path, [0.0, 0.2], [True, False], "clip.MP4", "yunet")
    assert yunet.process(("val", 0, video)) == (0, 2, 0.5)
    save_mask(path, [0.0], [True], "clip.MP4", "litert")
    with pytest.raises(ValueError, match="backend mismatch"):
        yunet.process(("val", 0, video))
    save_mask(path, [0.0], [True], "other.MP4", "yunet")
    with pytest.raises(ValueError, match="split drift"):
        yunet.process(("val", 0, video))

    path.unlink()
    frames = np.stack([grey(), grey()])
    times = np.array([0.0, 0.2])
    monkeypatch.setattr(yunet, "stream", lambda v: (times, frames))
    monkeypatch.setattr(yunet, "detector", lambda: FakeNet(face()))
    i, n, mean = yunet.process(("val", 0, video))
    assert (i, n, mean) == (0, 2, 1.0)
    with np.load(path) as saved:
        assert set(saved.files) == {"time", "valid", "file", "backend"}
        assert saved["file"].item() == "clip.MP4"
        assert saved["backend"].item() == "yunet"
        assert np.array_equal(saved["time"], times)
        assert saved["valid"].tolist() == [True, True]


def test_cli_val_workers_and_test_lock(tmp_path, monkeypatch):
    monkeypatch.setattr(yunet, "OUT", tmp_path)
    monkeypatch.setattr(sys, "argv", ["texting_yunet.py", "val", "--workers", "4"])
    called = {}

    def records(split, allow_test=False):
        called["split"] = split
        called["allow_test"] = allow_test
        return [{"file": "a.MP4"}, {"file": "b.MP4"}]

    class Pool:
        def __init__(self, workers):
            called["workers"] = workers

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def map(self, fn, jobs):
            called["jobs"] = list(jobs)
            return [(i, 0, 0.0) for i, _, _ in jobs]

    monkeypatch.setattr(yunet, "records", records)
    monkeypatch.setattr(yunet, "ProcessPoolExecutor", Pool)
    yunet.main()
    assert called["split"] == "val"
    assert called["workers"] == 4
    assert called["jobs"] == [("val", 0, {"file": "a.MP4"}), ("val", 1, {"file": "b.MP4"})]

    monkeypatch.setattr(sys, "argv", ["texting_yunet.py", "test", "--workers", "4"])
    (tmp_path / "lock.json").write_text("{}")
    with pytest.raises(ValueError, match="no frozen weights"):
        yunet.main()
