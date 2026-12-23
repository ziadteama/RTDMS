"""Synthetic checks for causal texting EMA, val search, and load guards."""

import hashlib
import inspect
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_smooth import (  # noqa: E402
    ALPHAS,
    DWELLS,
    THRESHOLDS,
    apply,
    ema,
    load_val,
    search,
)
from texting_wide_eval import evaluate  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def clip(events, scores, valid=None, driver="d1"):
    scores = np.asarray(scores, float)
    mask = np.ones(len(scores), bool) if valid is None else np.asarray(valid, bool)
    video = dict(events=events, driver=driver, file="synthetic.mp4")
    return video, clock(len(scores)), scores, mask


def test_ema_is_causal_and_label_free():
    t, p, valid = clock(4), np.array([0.0, 1.0, 0.0, 1.0]), np.ones(4, bool)
    first = ema(t, p, valid, 0.5)
    changed = p.copy()
    changed[-1] = 0.0
    second = ema(t, changed, valid, 0.5)
    assert np.array_equal(first[:-1], second[:-1])
    assert first[1] == pytest.approx(0.5)
    assert "events" not in inspect.signature(ema).parameters
    assert np.array_equal(ema(t, p, valid, 1.0), p)


def test_ema_resets_on_invalid_gap_and_nonmonotonic():
    p = np.array([1.0, 0.0, 1.0])
    held = ema(clock(3), p, np.ones(3, bool), 0.5)
    assert held[2] == pytest.approx(0.75)
    broken = ema(clock(3), p, np.array([True, False, True]), 0.5)
    assert broken[2] == pytest.approx(1.0)
    gapped = ema(np.array([0.0, 0.2, 0.46]), p, np.ones(3, bool), 0.5)
    assert gapped[2] == pytest.approx(1.0)
    even = ema(np.array([0.0, 0.25, 0.5]), p, np.ones(3, bool), 0.5)
    assert even[2] == pytest.approx(0.75)
    back = ema(np.array([0.0, 0.2, 0.1]), p, np.ones(3, bool), 0.5)
    assert back[2] == pytest.approx(1.0)


def test_search_keeps_evaluate_denominators():
    data = [
        clip([[0.0, 2.0, 5]], [0.9] * 10),
        clip([[0.0, 2.0, 0]], [0.1] * 10, driver="d2"),
    ]
    raw = evaluate("val", data, 0.5, 0.39)
    same = evaluate("val", apply(data, 1.0), 0.5, 0.39)
    assert raw["stats"]["positives"] == same["stats"]["positives"] == 1
    assert raw["stats"]["negative_hours"] == same["stats"]["negative_hours"]
    report = search(data)
    assert report["split"] == "val"
    assert report["alphas"] == list(ALPHAS)
    assert report["thresholds"][0] == 0.1 and report["thresholds"][-1] == 0.85
    assert report["dwells"] == list(DWELLS)
    best = report["best"]
    assert best["stats"]["positives"] == 1
    assert best["alpha"] in ALPHAS and best["dwell"] in DWELLS
    assert best["threshold"] in THRESHOLDS
    smoothed = apply(data, best["alpha"])
    exact = evaluate("val", smoothed, best["threshold"], best["dwell"])
    assert exact["stats"] == best["stats"]
    assert exact["hands"][5]["positives"] == 1


def save_npz(path, **arrays):
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in arrays.items():
            buf = io.BytesIO()
            np.save(buf, np.asanyarray(value))
            archive.writestr(name + ".npy", buf.getvalue())


def _write_pair(folder, digest, video, t, p, valid, source=None, mask_file=None, times=None):
    source = video["file"] if source is None else source
    mask_file = video["file"] if mask_file is None else mask_file
    times = t if times is None else times
    save_npz(
        folder / f"val-0-{digest[:16]}.npz",
        t=t,
        p=p,
        source=source,
        good=np.ones(len(t), bool),
    )
    save_npz(
        folder / "val-mask-0.npz",
        time=times,
        valid=valid,
        source=mask_file,
        backend="litert",
    )


def test_load_val_digest_source_clock(tmp_path):
    blob = b"synthetic-weights"
    digest = hashlib.sha256(blob).hexdigest()
    (tmp_path / "mirror.onnx").write_bytes(blob)
    (tmp_path / "export.json").write_text(json.dumps({"sha256": digest}))
    video = dict(events=[[0.0, 1.0, 5]], driver="d1", file="synthetic.mp4")
    t, p, valid = clock(5), np.linspace(0.1, 0.9, 5), np.ones(5, bool)
    _write_pair(tmp_path, digest, video, t, p, valid)
    loaded = load_val(tmp_path, [video])
    assert loaded[0][0]["file"] == "synthetic.mp4"
    assert np.array_equal(loaded[0][2], p)
    (tmp_path / "export.json").write_text(json.dumps({"sha256": "0" * 64}))
    with pytest.raises(ValueError, match="model drift"):
        load_val(tmp_path, [video])
    (tmp_path / "export.json").write_text(json.dumps({"sha256": digest}))
    _write_pair(tmp_path, digest, video, t, p, valid, source="other.mp4")
    with pytest.raises(ValueError, match="clock mismatch"):
        load_val(tmp_path, [video])
    _write_pair(tmp_path, digest, video, t, p, valid, times=t + 0.01)
    with pytest.raises(ValueError, match="clock mismatch"):
        load_val(tmp_path, [video])


def test_cli_writes_val_smooth(tmp_path, monkeypatch):
    import texting_smooth as smooth

    blob = b"synthetic-weights"
    digest = hashlib.sha256(blob).hexdigest()
    (tmp_path / "mirror.onnx").write_bytes(blob)
    (tmp_path / "export.json").write_text(json.dumps({"sha256": digest}))
    video = dict(events=[[0.0, 2.0, 5], [2.0, 4.0, 0]], driver="d1", file="synthetic.mp4")
    t = clock(20)
    p = np.array([0.9] * 10 + [0.1] * 10)
    _write_pair(tmp_path, digest, video, t, p, np.ones(20, bool))
    monkeypatch.setattr(smooth, "OUT", tmp_path)
    monkeypatch.setattr(smooth, "records", lambda split, allow_test=False: [video])
    report = smooth.run(tmp_path)
    saved = json.loads((tmp_path / "val-smooth.json").read_text())
    assert saved["best"]["stats"]["positives"] == report["best"]["stats"]["positives"] == 1
    assert saved["split"] == "val"
