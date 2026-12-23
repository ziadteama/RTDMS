"""Synthetic checks for val-only paired mined vs base ONNX eval."""

import hashlib
import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
import texting_mined_eval as mined  # noqa: E402
from texting_wide_eval import evaluate  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def video(name="synthetic.mp4"):
    return dict(events=[[0.0, 2.0, 5], [2.0, 4.0, 0]], driver="d1", file=name)


def write_model(folder, blob):
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "mirror.onnx").write_bytes(blob)
    sha = hashlib.sha256(blob).hexdigest()
    (folder / "export.json").write_text(json.dumps({"sha256": sha}), encoding="utf-8")
    return sha


def setup_models(tmp_path):
    base = write_model(tmp_path / "mined-v1" / "base", b"base-weights")
    mined_sha = write_model(tmp_path / "mined-v1" / "mined", b"mined-weights")
    return {"base": base, "mined": mined_sha}


def frames_for(t, fill=40):
    return np.full((len(t), 192, 256), fill, np.uint8)


class FakeNet:
    def __init__(self, name):
        self.name = name
        self.batches = []

    def run(self, _, feed):
        grey = feed["grey"]
        self.batches.append(tuple(grey.shape))
        n = len(grey)
        logits = np.zeros((n, 8), dtype=np.float32)
        logits[:, 1] = 4.0 if self.name == "base" else 0.0
        logits[:, 0] = 0.0 if self.name == "base" else 4.0
        return (logits,)


def bind(monkeypatch, tmp_path, videos, clocks, valids, scores=None):
    shas = setup_models(tmp_path)
    seen = {"stream": [], "records": [], "load": []}
    nets = {name: FakeNet(name) for name in mined.NAMES}

    def fake_records(split, allow_test=False):
        seen["records"].append((split, allow_test))
        if split != "val" or allow_test:
            raise AssertionError("test split")
        return list(videos)

    def fake_load(split, name, root=None):
        seen["load"].append((split, name, Path(root) if root is not None else None))
        if split != "val" or name != "large":
            raise AssertionError("load")
        rows = []
        for v, t, valid in zip(videos, clocks, valids, strict=True):
            p = np.zeros(len(t)) if scores is None else scores
            rows.append((v, np.asarray(t), np.asarray(p, dtype=float), np.asarray(valid, bool)))
        return rows

    def fake_stream(item):
        seen["stream"].append(item["file"])
        t = clocks[videos.index(item)]
        return np.asarray(t), frames_for(t)

    def fake_session(path):
        name = Path(path).parent.name
        return nets[name]

    monkeypatch.setattr(mined, "records", fake_records)
    monkeypatch.setattr(mined, "load", fake_load)
    monkeypatch.setattr(mined, "stream", fake_stream)
    monkeypatch.setattr(mined, "session", fake_session)
    mined._LOCAL.key = None
    return shas, seen, nets


def test_constants_and_no_test_split():
    assert mined.SPLIT == "val"
    assert mined.MODEL == "large"
    assert mined.NAMES == ("base", "mined")
    assert mined.HIGHS == (0.15, 0.25, 0.35, 0.45, 0.55, 0.7, 0.85)
    assert mined.DWELLS == (0.39, 0.79, 1.19, 1.59)
    assert mined.CHUNK == 24
    source = inspect.getsource(mined)
    assert "allow_test" not in source
    assert 'records("test")' not in source
    assert "test-" not in source


def test_digest_requires_export_sha(tmp_path):
    shas = setup_models(tmp_path)
    assert mined.digest("base", tmp_path) == shas["base"]
    (tmp_path / "mined-v1" / "base" / "export.json").write_text(
        json.dumps({"sha256": "0" * 64}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match="model drift"):
        mined.digest("base", tmp_path)


def test_session_is_single_thread_cpu(monkeypatch):
    seen = {}

    class Options:
        intra_op_num_threads = 0
        inter_op_num_threads = 0

    def fake_session(path, options, providers):
        seen["path"] = path
        seen["intra"] = options.intra_op_num_threads
        seen["inter"] = options.inter_op_num_threads
        seen["providers"] = providers
        return object()

    monkeypatch.setattr(mined.ort, "SessionOptions", Options)
    monkeypatch.setattr(mined.ort, "InferenceSession", fake_session)
    mined.session("mirror.onnx")
    assert seen["intra"] == 1 and seen["inter"] == 1
    assert seen["providers"] == ["CPUExecutionProvider"]


def test_decode_once_chunks_and_metrics(tmp_path, monkeypatch):
    item = video()
    t = clock(50)
    valid = np.ones(50, bool)
    valid[3] = False
    shas, seen, nets = bind(monkeypatch, tmp_path, [item], [t], [valid])
    rows = mined.run(1, tmp_path)
    assert seen["records"] == [("val", False)]
    assert seen["load"] == [("val", "large", tmp_path)]
    assert seen["stream"] == ["synthetic.mp4"]
    assert [shape[0] for shape in nets["base"].batches] == [24, 24, 2]
    assert [shape[0] for shape in nets["mined"].batches] == [24, 24, 2]
    assert nets["base"].batches[0][1:] == (1, 192, 256)
    saved = json.loads((tmp_path / "mined-v1" / "metrics.json").read_text(encoding="utf-8"))
    assert len(saved) == len(rows) == 2 * 7 * 4
    assert {row["model"] for row in saved} == {"base", "mined"}
    cache = tmp_path / "mined-v1" / "val-0.npz"
    with np.load(cache) as shard:
        assert set(shard.files) == set(mined.KEYS)
        assert shard["source"].item() == "synthetic.mp4"
        assert np.array_equal(shard["t"], t)
        assert shard["base_sha"].item() == shas["base"]
        assert shard["mined_sha"].item() == shas["mined"]
        base = shard["base"].copy()
        mined_scores = shard["mined"].copy()
        assert "frames" not in shard.files and "good" not in shard.files
    packed = [(item, t, base, valid)]
    sample = next(
        row
        for row in saved
        if row["model"] == "base" and row["threshold"] == 0.35 and row["dwell"] == 0.79
    )
    exact = evaluate("val", packed, 0.35, 0.79)
    assert sample["stats"] == exact["stats"]
    assert sample["strict_stats"] == exact["strict_stats"]
    mined_row = next(
        row
        for row in saved
        if row["model"] == "mined" and row["threshold"] == 0.15 and row["dwell"] == 0.39
    )
    mined_exact = evaluate("val", [(item, t, mined_scores, valid)], 0.15, 0.39)
    assert mined_row["stats"] == mined_exact["stats"]
    assert not list((tmp_path / "mined-v1").glob("*.png"))
    assert not list((tmp_path / "mined-v1").glob("*.mp4"))


def test_resume_skips_decode(tmp_path, monkeypatch):
    item = video()
    t = clock(10)
    valid = np.ones(10, bool)
    bind(monkeypatch, tmp_path, [item], [t], [valid])
    mined.run(1, tmp_path)
    seen = {"stream": 0}

    def boom(_item):
        seen["stream"] += 1
        raise AssertionError("decode")

    monkeypatch.setattr(mined, "stream", boom)
    rows = mined.run(1, tmp_path)
    assert seen["stream"] == 0
    assert len(rows) == 56


def test_cache_rejects_source_clock_digest(tmp_path, monkeypatch):
    item = video()
    t = clock(10)
    valid = np.ones(10, bool)
    shas, _, _ = bind(monkeypatch, tmp_path, [item], [t], [valid])
    mined.run(1, tmp_path)
    path = tmp_path / "mined-v1" / "val-0.npz"
    with np.load(path) as shard:
        payload = {key: shard[key] for key in shard.files}
    np.savez(path, **{**payload, "source": "other.mp4"})
    with pytest.raises(ValueError, match="source"):
        mined.run(1, tmp_path)
    np.savez(path, **{**payload, "t": t + 0.01})
    with pytest.raises(ValueError, match="clock"):
        mined.run(1, tmp_path)
    np.savez(path, **{**payload, "base_sha": "0" * 64})
    with pytest.raises(ValueError, match="digest"):
        mined.run(1, tmp_path)
    np.savez(path, **payload)
    mined.run(1, tmp_path)
    assert shas["base"] == payload["base_sha"].item()


def test_stream_clock_must_match_load(tmp_path, monkeypatch):
    item = video()
    t = clock(10)
    bind(monkeypatch, tmp_path, [item], [t], [np.ones(10, bool)])
    monkeypatch.setattr(mined, "stream", lambda _item: (t + 0.01, frames_for(t)))
    with pytest.raises(ValueError, match="clock"):
        mined.run(1, tmp_path)
    assert not (tmp_path / "mined-v1" / "val-0.npz").exists()


def test_cli_workers_default(monkeypatch):
    called = []

    def fake_run(workers=4, root=None):
        called.append((workers, root))
        return []

    monkeypatch.setattr(mined, "run", fake_run)
    mined.main([])
    mined.main(["--workers", "2"])
    assert called == [(4, None), (2, None)]
