"""Synthetic checks for val grid, exclusive lock, and sealed test score."""

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
import texting_select as select  # noqa: E402
import texting_wide_eval as ev  # noqa: E402
from texting_smooth import apply  # noqa: E402
from texting_wide_eval import evaluate  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def save_npz(path, **arrays):
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in arrays.items():
            buf = io.BytesIO()
            np.save(buf, np.asanyarray(value))
            archive.writestr(name + ".npy", buf.getvalue())


def write_export(folder, blob=b"synthetic-weights"):
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(blob).hexdigest()
    (folder / "mirror.onnx").write_bytes(blob)
    (folder / "export.json").write_text(json.dumps({"sha256": digest}), encoding="utf-8")
    return digest


def write_manifest(base):
    folder = base / "syndd"
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "manifest.json").write_text('{"videos":{}}', encoding="utf-8")


def write_clip(
    root, folder, split, digest, video, t, p, valid, source=None, times=None, backend="litert"
):
    source = video["file"] if source is None else source
    times = t if times is None else times
    save_npz(
        folder / f"{split}-0-{digest[:16]}.npz",
        t=t,
        p=p,
        source=source,
        good=np.ones(len(t), bool),
    )
    save_npz(
        root / f"{split}-mask-0.npz",
        time=times,
        valid=valid,
        source=video["file"],
        backend=backend,
    )


def videos_for(split, allow_test=False):
    if split == "test" and not allow_test:
        raise ValueError("test locked")
    return [dict(events=[[0.0, 2.0, 5], [2.0, 4.0, 0]], driver="d1", file="synthetic.mp4")]


def setup_split(tmp_path, monkeypatch, name="small", split="val"):
    write_manifest(tmp_path)
    folder = tmp_path if name == "small" else tmp_path / "large"
    digest = write_export(folder)
    video = videos_for(split, allow_test=True)[0]
    t = clock(20)
    p = np.array([0.9] * 10 + [0.1] * 10)
    write_clip(tmp_path, folder, split, digest, video, t, p, np.ones(20, bool))
    monkeypatch.setattr(select, "records", videos_for)
    return folder, digest, video, t, p


def test_grid_constants_and_exact_rows(tmp_path, monkeypatch):
    folder, _, video, t, p = setup_split(tmp_path, monkeypatch)
    rows = select.grid("small", tmp_path)
    saved = json.loads((folder / "grid.json").read_text(encoding="utf-8"))
    assert select.ALPHAS == (0.25, 0.5, 1.0)
    assert select.HIGHS == (0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.45, 0.55, 0.7, 0.8, 0.9)
    assert select.DWELLS == (0.19, 0.39, 0.79, 1.19, 1.59, 1.99)
    assert len(saved) == len(rows) == 3 * 11 * 6
    data = [(video, t, p, np.ones(20, bool))]
    sample = next(
        r for r in saved if r["alpha"] == 0.5 and r["threshold"] == 0.25 and r["dwell"] == 0.39
    )
    exact = evaluate("val", apply(data, 0.5), 0.25, 0.39)
    assert sample["stats"] == exact["stats"]
    assert sample["split"] == "val"


def test_load_source_time_hash_backend(tmp_path, monkeypatch):
    folder, digest, video, t, p = setup_split(tmp_path, monkeypatch)
    loaded = select.load("val", "small", tmp_path)
    assert loaded[0][0]["file"] == "synthetic.mp4"
    (folder / "export.json").write_text(json.dumps({"sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="model drift"):
        select.load("val", "small", tmp_path)
    (folder / "export.json").write_text(json.dumps({"sha256": digest}), encoding="utf-8")
    write_clip(tmp_path, folder, "val", digest, video, t, p, np.ones(20, bool), source="other.mp4")
    with pytest.raises(ValueError, match="source"):
        select.load("val", "small", tmp_path)
    write_clip(tmp_path, folder, "val", digest, video, t, p, np.ones(20, bool), times=t + 0.01)
    with pytest.raises(ValueError, match="time"):
        select.load("val", "small", tmp_path)
    write_clip(tmp_path, folder, "val", digest, video, t, p, np.ones(20, bool), backend="yunet")
    with pytest.raises(ValueError, match="mask backend"):
        select.load("val", "small", tmp_path)


def test_large_uses_shared_masks(tmp_path, monkeypatch):
    folder, _, _, _, p = setup_split(tmp_path, monkeypatch, name="large")
    loaded = select.load("val", "large", tmp_path)
    assert np.array_equal(loaded[0][2], p)
    assert (tmp_path / "val-mask-0.npz").exists()
    assert not (folder / "val-mask-0.npz").exists()


def test_lock_exclusive_and_fields(tmp_path, monkeypatch):
    setup_split(tmp_path, monkeypatch)
    select.grid("small", tmp_path)
    payload = select.lock("small", 0.5, 0.25, 0.39, tmp_path, tmp_path)
    saved = json.loads((tmp_path / "lock.json").read_text(encoding="utf-8"))
    assert saved == payload
    assert saved["model"] == "small"
    assert saved["high"] == 0.25 and saved["low"] == pytest.approx(0.15)
    assert saved["dwell"] == 0.39 and saved["alpha"] == 0.5
    assert saved["backend"] == "litert"
    assert saved["sha256"] == hashlib.sha256(b"synthetic-weights").hexdigest()
    assert saved["manifest_sha256"] == select.manifest_sha(tmp_path)
    with pytest.raises(FileExistsError):
        select.lock("small", 0.5, 0.25, 0.39, tmp_path, tmp_path)
    with pytest.raises(ValueError, match="not on grid"):
        select.chosen("small", 0.5, 0.3, 0.39, tmp_path)


def test_score_verifies_lock_and_exclusive(tmp_path, monkeypatch):
    folder, digest, video, t, p = setup_split(tmp_path, monkeypatch)
    select.grid("small", tmp_path)
    select.lock("small", 1.0, 0.35, 0.19, tmp_path, tmp_path)
    write_clip(tmp_path, folder, "test", digest, video, t, p, np.ones(20, bool))
    row = select.score("small", tmp_path, tmp_path)
    saved = json.loads((folder / "test-final.json").read_text(encoding="utf-8"))
    data = apply([(video, t, p, np.ones(20, bool))], 1.0)
    exact = evaluate("test", data, 0.35, 0.19)
    assert saved["stats"] == exact["stats"] == row["stats"]
    assert saved["alpha"] == 1.0 and saved["split"] == "test"
    with pytest.raises(FileExistsError):
        select.score("small", tmp_path, tmp_path)
    (tmp_path / "lock.json").write_text(
        json.dumps({**json.loads((tmp_path / "lock.json").read_text()), "model": "large"}),
        encoding="utf-8",
    )
    (folder / "test-final.json").unlink()
    with pytest.raises(ValueError, match="lock"):
        select.score("small", tmp_path, tmp_path)


def test_cli_grid_lock_score(tmp_path, monkeypatch):
    folder, digest, video, t, p = setup_split(tmp_path, monkeypatch)
    monkeypatch.setattr(select, "OUT", tmp_path)
    monkeypatch.setattr(select, "BASE", tmp_path)
    select.main(["grid", "--model", "small"])
    assert (folder / "grid.json").exists()
    select.main(["lock", "--model", "small", "--alpha", "0.25", "--high", "0.1", "--dwell", "0.79"])
    write_clip(tmp_path, folder, "test", digest, video, t, p, np.ones(20, bool))
    select.main(["score", "--model", "small"])
    assert (folder / "test-final.json").exists()


def _no_test_read(split, allow_test=False):
    raise AssertionError("test read before lock")


def test_predict_requires_lock_hash_manifest(tmp_path, monkeypatch):
    folder, digest, video, t, p = setup_split(tmp_path, monkeypatch)
    monkeypatch.setattr(ev, "records", _no_test_read)
    with pytest.raises((FileNotFoundError, ValueError)):
        select.predict("small", 4, tmp_path, tmp_path)
    select.grid("small", tmp_path)
    select.lock("small", 0.5, 0.25, 0.39, tmp_path, tmp_path)
    (folder / "export.json").write_text(json.dumps({"sha256": "0" * 64}), encoding="utf-8")
    with pytest.raises(ValueError, match="model drift|lock"):
        select.predict("small", 4, tmp_path, tmp_path)
    (folder / "export.json").write_text(json.dumps({"sha256": digest}), encoding="utf-8")
    (tmp_path / "syndd" / "manifest.json").write_text('{"videos":{"x":1}}', encoding="utf-8")
    with pytest.raises(ValueError, match="lock"):
        select.predict("small", 4, tmp_path, tmp_path)


def test_predict_routes_to_modeldir(tmp_path, monkeypatch):
    for name in ("small", "large"):
        folder, digest, video, t, p = setup_split(tmp_path / name, monkeypatch, name=name)
        root = tmp_path / name
        select.grid(name, root)
        select.lock(name, 0.5, 0.25, 0.39, root, root)
        write_clip(root, folder, "test", digest, video, t, p, np.ones(20, bool))
        seen = []

        def fake_records(split, allow_test=False, video=video, seen=seen):
            seen.append((split, allow_test))
            return [video]

        monkeypatch.setattr(ev, "records", fake_records)
        previous = ev.OUT
        select.predict(name, 4, root, root)
        assert ev.OUT == previous
        assert seen == [("test", True)]
        assert (folder / f"test-0-{digest[:16]}.npz").exists()
        if name == "large":
            assert not (folder / "lock.json").exists()
            assert (root / "lock.json").exists()
            assert not (root / f"test-0-{digest[:16]}.npz").exists()
        assert not (folder / "test-final.json").exists()


def test_cli_predict_workers_default(tmp_path, monkeypatch):
    folder, digest, video, t, p = setup_split(tmp_path, monkeypatch)
    monkeypatch.setattr(select, "OUT", tmp_path)
    monkeypatch.setattr(select, "BASE", tmp_path)
    select.grid("small", tmp_path)
    select.lock("small", 0.25, 0.1, 0.79, tmp_path, tmp_path)
    write_clip(tmp_path, folder, "test", digest, video, t, p, np.ones(20, bool))
    called = []

    def fake_run(split, mode, workers):
        called.append((split, mode, workers, Path(ev.OUT.folder), Path(ev.OUT.root)))

    monkeypatch.setattr(ev, "run", fake_run)
    select.main(["predict", "--model", "small"])
    assert called == [("test", "predict", 4, tmp_path, tmp_path)]
    select.main(["predict", "--model", "small", "--workers", "4"])
    assert called[-1][2] == 4
