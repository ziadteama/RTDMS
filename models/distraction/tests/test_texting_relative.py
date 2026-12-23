"""Synthetic checks for validation-only relative phone location."""

import hashlib
import inspect
import json
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_relative as rel  # noqa: E402


def landmarks(x0=40.0, y0=30.0, x1=80.0, y1=90.0):
    xy = np.zeros((468, 2), dtype=float)
    xy[:, 0] = np.linspace(x0, x1, 468)
    xy[:, 1] = np.linspace(y0, y1, 468)
    xy[0] = (x0, y0)
    xy[1] = (x1, y1)
    return xy


def face(xy=None):
    return SimpleNamespace(landmarks=landmarks() if xy is None else xy)


def heat_at(iy, ix, n=1):
    heat = np.zeros((n, 1, 24, 32), dtype=np.float32)
    heat[:, 0, iy, ix] = 1.0
    return heat


def logits(n):
    a = np.zeros((n, 8), dtype=np.float32)
    a[:, 1] = 4.0
    return a


class FakeMesh:
    def __init__(self, faces):
        self.faces = list(faces)
        self.seen = []

    def process(self, frame, t):
        self.seen.append((frame.shape, t))
        return self.faces.pop(0)

    def close(self):
        return None


class FakeSession:
    def __init__(self, n, iy=3, ix=5):
        self.n = n
        self.iy = iy
        self.ix = ix
        self.batches = []

    def run(self, _, feed):
        grey = feed["grey"]
        self.batches.append(grey.shape)
        n = len(grey)
        return logits(n), heat_at(self.iy, self.ix, n)


def write_export(folder, blob=b"joint"):
    folder.mkdir(parents=True, exist_ok=True)
    path = folder / "joint.onnx"
    path.write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    (folder / "export.json").write_text(json.dumps({"sha256": sha}), encoding="utf-8")
    return sha


def write_cache(folder, i, sha, video, t, p, q):
    np.savez(
        folder / f"val-{i}-{sha[:16]}.npz",
        source=video["file"],
        t=t,
        p=p,
        q=q,
        sha=sha,
    )


def patch_roots(monkeypatch, tmp_path):
    monkeypatch.setattr(rel, "OUT", tmp_path)
    monkeypatch.setattr(rel, "ROOT", tmp_path / "phone-head")
    monkeypatch.setattr(rel, "DEST", tmp_path / "relative-v1")


def test_peak_pixels_are_argmax_times_eight():
    px, py = rel.peaks(heat_at(3, 5, n=2))
    assert px.tolist() == [40.0, 40.0]
    assert py.tolist() == [24.0, 24.0]
    with pytest.raises(ValueError):
        rel.peaks(np.zeros((1, 24, 32)))


def test_signed_dy_and_abs_dx_from_landmark_box():
    ok, max_y, height, cx, width = rel.geometry(face())
    assert ok and max_y == 90.0 and height == 60.0 and cx == 60.0 and width == 40.0
    dy, dx = rel.offset(ok, max_y, height, cx, width, 40.0, 120.0)
    assert dy == pytest.approx(0.5)
    assert dx == pytest.approx(0.5)
    dy, dx = rel.offset(ok, max_y, height, cx, width, 80.0, 60.0)
    assert dy == pytest.approx(-0.5)
    assert dx == pytest.approx(0.5)


def test_invalid_face_zeros_offsets():
    assert rel.geometry(None)[0] is False
    assert rel.offset(False, 90.0, 60.0, 60.0, 40.0, 40.0, 120.0) == (0.0, 0.0)
    tiny = landmarks()
    tiny[:, 0] = 50.0
    assert rel.geometry(face(tiny))[0] is False


def test_digest_matches_export_json(tmp_path, monkeypatch):
    patch_roots(monkeypatch, tmp_path)
    sha = write_export(tmp_path / "phone-head")
    assert rel.digest() == sha
    (tmp_path / "phone-head" / "joint.onnx").write_bytes(b"other")
    with pytest.raises(ValueError, match="digest"):
        rel.digest()


def test_cli_defaults_to_four_workers_and_val_only():
    spec = inspect.signature(rel.main)
    assert spec.parameters["argv"].default is None
    parser_src = inspect.getsource(rel.main)
    assert "--workers" in parser_src
    assert "records(\"val\")" in parser_src
    assert "test" not in parser_src
    assert rel.WORKERS == 4


def test_process_writes_relative_shard(tmp_path, monkeypatch):
    patch_roots(monkeypatch, tmp_path)
    sha = write_export(tmp_path / "phone-head")
    video = {"file": "clip.mp4"}
    t = np.array([0.0, 0.2, 0.4])
    frames = np.full((3, 192, 256), 40, np.uint8)
    frames[:, 10, 10] = 80
    session = FakeSession(3, iy=3, ix=5)
    tracker = FakeMesh([face(), None, face()])
    monkeypatch.setattr(rel, "stream", lambda v: (t, frames.copy()))
    monkeypatch.setattr(rel, "mesh", lambda: tracker)
    monkeypatch.setattr(rel, "make_session", lambda path: session)
    p, q = rel.scores((logits(3), heat_at(3, 5, 3)))
    write_cache(tmp_path / "phone-head", 0, sha, video, t, p, q)
    i, n, rate = rel.process((0, video, sha))
    assert (i, n) == (0, 3)
    assert rate == pytest.approx(2 / 3)
    path = tmp_path / "relative-v1" / "val-0.npz"
    with np.load(path) as saved:
        assert set(saved.files) == {"t", "source", "valid", "dy", "dx", "p", "q", "sha"}
        assert saved["source"].item() == "clip.mp4"
        assert saved["sha"].item() == sha
        assert np.array_equal(saved["t"], t)
        assert saved["valid"].tolist() == [True, False, True]
        assert saved["dy"][1] == 0.0 and saved["dx"][1] == 0.0
        assert saved["dy"][0] == pytest.approx((24.0 - 90.0) / 60.0)
        assert saved["dx"][0] == pytest.approx(abs(40.0 - 60.0) / 40.0)
        assert np.allclose(saved["p"], p) and np.allclose(saved["q"], q)
        assert "landmarks" not in saved.files
    assert session.batches[0][1:] == (1, 192, 256)
    assert tracker.seen[0][0] == (192, 256)


def test_resume_skips_stream(tmp_path, monkeypatch):
    patch_roots(monkeypatch, tmp_path)
    sha = write_export(tmp_path / "phone-head")
    video = {"file": "clip.mp4"}
    t = np.array([0.0, 0.2])
    p = np.array([0.2, 0.3])
    q = np.array([0.4, 0.5])
    write_cache(tmp_path / "phone-head", 1, sha, video, t, p, q)
    dest = tmp_path / "relative-v1"
    dest.mkdir()
    np.savez(
        dest / "val-1.npz",
        t=t,
        source=video["file"],
        valid=np.array([True, False]),
        dy=np.array([0.1, 0.0]),
        dx=np.array([0.2, 0.0]),
        p=p,
        q=q,
        sha=sha,
    )

    def boom(_video):
        raise AssertionError("stream")

    monkeypatch.setattr(rel, "stream", boom)
    assert rel.process((1, video, sha)) == (1, 2, 0.5)


def test_cache_score_and_time_mismatch(tmp_path, monkeypatch):
    patch_roots(monkeypatch, tmp_path)
    sha = write_export(tmp_path / "phone-head")
    video = {"file": "clip.mp4"}
    t = np.array([0.0, 0.2])
    p = np.array([0.2, 0.3])
    q = np.array([0.4, 0.5])
    write_cache(tmp_path / "phone-head", 0, sha, video, t, p, q)
    rel.check_cache(0, video, t, p, q, sha)
    with pytest.raises(ValueError, match="cache drift"):
        rel.check_cache(0, video, t + 0.01, p, q, sha)
    with pytest.raises(ValueError, match="score drift"):
        rel.check_cache(0, video, t, p + 0.01, q, sha)


def test_main_uses_val_records(monkeypatch, tmp_path):
    patch_roots(monkeypatch, tmp_path)
    sha = write_export(tmp_path / "phone-head")
    seen = {}

    def fake_records(split, allow_test=False):
        seen["split"] = split
        seen["allow_test"] = allow_test
        return [{"file": "a.mp4"}, {"file": "b.mp4"}]

    class Pool:
        def __init__(self, workers):
            seen["workers"] = workers

        def __enter__(self):
            return self

        def __exit__(self, *args):
            return False

        def map(self, fn, jobs):
            seen["jobs"] = list(jobs)
            return [(i, 1, 1.0) for i, _, _ in jobs]

    monkeypatch.setattr(rel, "records", fake_records)
    monkeypatch.setattr(rel, "ProcessPoolExecutor", Pool)
    rel.main([])
    assert seen["split"] == "val" and seen["allow_test"] is False
    assert seen["workers"] == 4
    assert seen["jobs"] == [(0, {"file": "a.mp4"}, sha), (1, {"file": "b.mp4"}, sha)]
