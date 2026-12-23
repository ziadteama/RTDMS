"""Synthetic checks for hard-negative-only reuse of the paired mined fit."""

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_mined_fit as mined  # noqa: E402
import texting_negative_fit as negative  # noqa: E402
import texting_oof as oof  # noqa: E402
from texting_wide_data import group  # noqa: E402


def frames(n, seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (n, 192, 256), dtype=np.uint8)


def cohort():
    drivers, videos, labels, times = [], [], [], []
    names = ["userid06", "userid01", "userid04", "userid02", "userid05", "userid03"]
    actions = [0, 5, 1, 6, 2, 8, 3, 7, 4, 11, 9, 15]
    t = 0.0
    for i, name in enumerate(names):
        for video in (2 * i, 2 * i + 1):
            for k in range(2):
                drivers.append(name)
                videos.append(video)
                labels.append(actions[(i + k) % len(actions)])
                times.append(t)
                t += 0.5
    n = len(labels)
    p = 0.05 + 0.02 * (np.arange(n) % 7)
    p[0] = 0.15
    p[1] = 0.10
    p[2] = 0.149
    p[3] = 0.101
    return (
        frames(n, 3),
        np.array(labels),
        np.array(drivers),
        np.array(videos),
        np.array(times),
        p.astype(float),
    )


def write_hard(folder, labels, video_ids, times, p, fold):
    folder.mkdir(parents=True, exist_ok=True)
    np.savez(
        folder / "hard.npz",
        video_ids=video_ids,
        times=times,
        labels=labels,
        p=p,
        fold=fold,
    )


def bind(tmp_path, monkeypatch, data=None):
    images, labels, drivers, video_ids, times, p = cohort() if data is None else data
    monkeypatch.setattr(negative, "OUT", tmp_path)
    write_hard(tmp_path / "oof-v1", labels, video_ids, times, p, oof.folds(drivers))
    return images, labels, drivers, video_ids, times, p


def stub_fit(monkeypatch, seen, fail=False):
    def fake_fit(images, labels, p):
        seen.append(
            dict(
                dest=Path(mined.DEST),
                variants=mined.VARIANTS,
                hard_pos=mined.HARD_POS,
                images=np.array(images),
                labels=np.array(labels),
                p=np.array(p),
                extra=mined.extra(mined.targets(labels), p, True),
            )
        )
        if fail:
            raise RuntimeError("fit")
        folder = Path(mined.DEST) / "negative"
        folder.mkdir(parents=True, exist_ok=True)
        (folder / "mirror.onnx").write_bytes(b"onnx")
        report = dict(variant="negative", sha256="abc", fingerprint="fp")
        (folder / "export.json").write_text(json.dumps(report), encoding="utf-8")
        return {"negative": report}

    monkeypatch.setattr(mined, "fit", fake_fit)


def test_source_train_only_reuses_mined_fit():
    text = (root / "scripts" / "texting_negative_fit.py").read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    assert "texting_mined_fit" in text
    assert "mined.fit(" in body
    assert "HARD_POS = -1" in body
    assert "negative-v1" in body
    assert "records(" not in body
    assert "allow_test" not in body
    assert 'load("train")' not in body and 'load("val")' not in body
    assert "validation" not in body
    assert "test" not in body
    doc = inspect.getdoc(negative)
    assert "run(data)" in doc
    assert "No val or test" in doc
    source = inspect.getsource(negative)
    assert "collect()" in source


def test_hard_pos_minus_one_boosts_only_hard_negatives():
    _, labels, _, _, _, p = cohort()
    grouped = group(labels)
    saved = mined.HARD_POS
    try:
        mined.HARD_POS = -1
        weights = mined.extra(grouped, p, True)
    finally:
        mined.HARD_POS = saved
    pos = np.isin(grouped, mined.TEXTING)
    for i, (is_pos, score) in enumerate(zip(pos, p, strict=True)):
        want = 2.0 if (not is_pos and score >= mined.HARD_NEG) else 1.0
        assert weights[i] == want
    assert weights[pos].max() == 1.0
    assert mined.HARD_POS == 0.1


def test_aligned_accepts_exact_hard_npz(tmp_path, monkeypatch):
    data = bind(tmp_path, monkeypatch)
    images, labels, p = negative.aligned(data[:5])
    assert np.array_equal(images, data[0])
    assert np.array_equal(labels, data[1])
    assert np.allclose(p, data[5])


@pytest.mark.parametrize(
    "field,mutate",
    [
        ("times", lambda row: row.__setitem__(4, row[4] + 0.01)),
        ("labels", lambda row: row[1].__setitem__(0, 5 if row[1][0] != 5 else 0)),
        ("video_ids", lambda row: row[3].__setitem__(0, 99)),
        ("fold", None),
    ],
)
def test_aligned_rejects_drift(tmp_path, monkeypatch, field, mutate):
    images, labels, drivers, video_ids, times, p = bind(tmp_path, monkeypatch)
    if field == "fold":
        fold = oof.folds(drivers).copy()
        fold[0] = (int(fold[0]) + 1) % 3
        write_hard(tmp_path / "oof-v1", labels, video_ids, times, p, fold)
    else:
        row = [images, labels.copy(), drivers, video_ids.copy(), times.copy(), p]
        mutate(row)
        images, labels, drivers, video_ids, times, p = row
    with pytest.raises(ValueError, match="drift"):
        negative.aligned((images, labels, drivers, video_ids, times))


def test_run_overrides_fit_writes_negative_and_restores(tmp_path, monkeypatch):
    data = bind(tmp_path, monkeypatch)
    old_mined = tmp_path / "mined-v1"
    old_mined.mkdir()
    marker = old_mined / "keep.txt"
    marker.write_text("paired", encoding="utf-8")
    hard_before = (tmp_path / "oof-v1" / "hard.npz").read_bytes()
    seen = []
    stub_fit(monkeypatch, seen)
    before = (mined.DEST, mined.VARIANTS, mined.HARD_POS)
    summary = negative.run(data[:5])
    assert (mined.DEST, mined.VARIANTS, mined.HARD_POS) == before
    assert len(seen) == 1
    call = seen[0]
    assert call["dest"] == tmp_path / "negative-v1"
    assert call["variants"] == (("negative", True),)
    assert call["hard_pos"] == -1
    assert np.array_equal(call["images"], data[0])
    assert np.array_equal(call["labels"], data[1])
    assert np.allclose(call["p"], data[5])
    grouped = group(data[1])
    pos = np.isin(grouped, mined.TEXTING)
    assert np.array_equal(call["extra"][pos], np.ones(int(pos.sum()), dtype=np.float32))
    folder = tmp_path / "negative-v1" / "negative"
    assert (folder / "export.json").exists()
    assert (folder / "mirror.onnx").exists()
    saved = json.loads((tmp_path / "negative-v1" / "summary.json").read_text(encoding="utf-8"))
    expect = negative.counts(data[1], data[5])
    assert saved["frames"] == expect["frames"] == len(data[1])
    assert saved["hard_negative"] == expect["hard_negative"] == saved["boosted"]
    assert saved["hard_positive"] == expect["hard_positive"]
    assert saved["hard_pos"] == -1
    assert summary["export"]["variant"] == "negative"
    assert marker.read_text(encoding="utf-8") == "paired"
    assert (tmp_path / "oof-v1" / "hard.npz").read_bytes() == hard_before
    assert not (tmp_path / "mined-v1" / "negative").exists()
    leftover = list((tmp_path / "negative-v1").glob("*.part"))
    assert leftover == []


def test_run_restores_globals_when_fit_fails(tmp_path, monkeypatch):
    data = bind(tmp_path, monkeypatch)
    seen = []
    stub_fit(monkeypatch, seen, fail=True)
    before = (mined.DEST, mined.VARIANTS, mined.HARD_POS)
    with pytest.raises(RuntimeError, match="fit"):
        negative.run(data[:5])
    assert (mined.DEST, mined.VARIANTS, mined.HARD_POS) == before
    assert not (tmp_path / "negative-v1" / "summary.json").exists()


def test_run_rejects_drift_before_fit(tmp_path, monkeypatch):
    images, labels, drivers, video_ids, times, p = bind(tmp_path, monkeypatch)
    seen = []
    stub_fit(monkeypatch, seen)
    times = times.copy()
    times[0] += 1
    with pytest.raises(ValueError, match="drift"):
        negative.run((images, labels, drivers, video_ids, times))
    assert seen == []
    assert not (tmp_path / "negative-v1").exists()
