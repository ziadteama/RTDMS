"""Synthetic checks for grouped train-driver OOF mining."""

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_oof as oof  # noqa: E402
from texting_wide_data import group  # noqa: E402


def frames(n, seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (n, 192, 256), dtype=np.uint8)


def cohort():
    # Six drivers, two videos each, mixed raw actions. Sorted names round-robin.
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
    return frames(n, 3), np.array(labels), np.array(drivers), np.array(videos), np.array(times)


def test_round_robin_keeps_driver_videos_together():
    images, labels, drivers, video_ids, times = cohort()
    assigned = oof.folds(drivers)
    assert list(sorted(set(drivers))) == [
        "userid01",
        "userid02",
        "userid03",
        "userid04",
        "userid05",
        "userid06",
    ]
    expect = {
        "userid01": 0,
        "userid02": 1,
        "userid03": 2,
        "userid04": 0,
        "userid05": 1,
        "userid06": 2,
    }
    order = ["userid06", "userid01", "userid04", "userid02", "userid05", "userid03"]
    for driver, fold in expect.items():
        mask = drivers == driver
        video = 2 * order.index(driver)
        assert set(assigned[mask]) == {fold}
        assert set(video_ids[mask]) == {video, video + 1}
    for video in np.unique(video_ids):
        assert len(set(assigned[video_ids == video])) == 1
        assert len(set(drivers[video_ids == video])) == 1


def test_source_train_only_imagenet_small():
    text = (root / "scripts" / "texting_oof.py").read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    assert "build(True)" in body
    assert "texting_wide_fit" in text or "from texting_wide_fit import" in text
    assert "group(labels)" in body
    assert "records(" not in body
    assert "load(" not in body.replace("np.load(", "")
    assert "allow_test" not in body
    assert "records('val')" not in body and 'records("val")' not in body
    assert "records('test')" not in body and 'records("test")' not in body
    assert "best.pt" not in body
    assert "large" not in body
    doc = inspect.getdoc(oof)
    assert "no val" in doc.lower()
    assert oof.FOLDS == 3 and oof.EPOCHS == 3 and oof.HARD == 0.15


def stub_train(monkeypatch, seen):
    def fake_train(images, grouped, train_idx):
        seen.append(("train", np.array(train_idx), np.array(grouped[train_idx])))
        return {"idx": np.array(train_idx)}

    def fake_infer(net, images, idx):
        seen.append(("infer", np.array(idx), np.array(net["idx"])))
        # Distinct OOF scores from hold-out index; never uses train rows.
        return 0.05 + 0.02 * (idx % 7)

    monkeypatch.setattr(oof, "train_fold", fake_train)
    monkeypatch.setattr(oof, "infer", fake_infer)


def test_run_oof_alignment_leakage_and_artifacts(tmp_path, monkeypatch):
    monkeypatch.setattr(oof, "DEST", tmp_path / "oof-v1")
    images, labels, drivers, video_ids, times = cohort()
    seen = []
    stub_train(monkeypatch, seen)
    scores = oof.run(images, labels, drivers, video_ids, times)
    assigned = oof.folds(drivers)
    assert scores.shape == (len(labels),)
    assert scores.dtype == float
    trains = [row for row in seen if row[0] == "train"]
    infers = [row for row in seen if row[0] == "infer"]
    assert len(trains) == 3 and len(infers) == 3
    grouped = group(labels)
    for fold, ((_, train_idx, train_y), (_, hold, trained)) in enumerate(
        zip(trains, infers, strict=True)
    ):
        assert np.array_equal(train_idx, np.flatnonzero(assigned != fold))
        assert np.array_equal(hold, np.flatnonzero(assigned == fold))
        assert np.array_equal(trained, train_idx)
        assert set(drivers[train_idx]).isdisjoint(set(drivers[hold]))
        assert set(video_ids[train_idx]).isdisjoint(set(video_ids[hold]))
        assert np.array_equal(train_y, grouped[train_idx])
        assert np.allclose(scores[hold], 0.05 + 0.02 * (hold % 7))
        saved = np.load(tmp_path / "oof-v1" / f"fold-{fold}.npz")
        assert np.array_equal(saved["idx"], hold)
        assert np.allclose(saved["p"], scores[hold])
        assert str(saved["fingerprint"]) == oof.fingerprint(
            images, labels, drivers, video_ids, times
        )
        assert set(saved.files) == {"idx", "p", "fingerprint"}
    hard = np.load(tmp_path / "oof-v1" / "hard.npz")
    assert set(hard.files) == {"video_ids", "times", "labels", "p", "fold"}
    assert np.array_equal(hard["video_ids"], video_ids)
    assert np.allclose(hard["times"], times)
    assert np.array_equal(hard["labels"], labels)
    assert np.allclose(hard["p"], scores)
    assert np.array_equal(hard["fold"], assigned)
    report = json.loads((tmp_path / "oof-v1" / "summary.json").read_text(encoding="utf-8"))
    hot = scores >= 0.15
    expect = {}
    for action in range(16):
        if action in (5, 6):
            continue
        n = int(((labels == action) & hot).sum())
        if n:
            expect[str(action)] = n
    assert report["false_positives"] == expect
    assert report["threshold"] == 0.15
    leftover = list((tmp_path / "oof-v1").glob("*.part"))
    assert leftover == []


def test_resume_skips_matching_folds(tmp_path, monkeypatch):
    monkeypatch.setattr(oof, "DEST", tmp_path / "oof-v1")
    images, labels, drivers, video_ids, times = cohort()
    seen = []
    stub_train(monkeypatch, seen)
    first = oof.run(images, labels, drivers, video_ids, times)
    seen.clear()
    second = oof.run(images, labels, drivers, video_ids, times)
    assert seen == []
    assert np.allclose(first, second)


def test_fingerprint_mismatch_retrains(tmp_path, monkeypatch):
    monkeypatch.setattr(oof, "DEST", tmp_path / "oof-v1")
    images, labels, drivers, video_ids, times = cohort()
    seen = []
    stub_train(monkeypatch, seen)
    oof.run(images, labels, drivers, video_ids, times)
    seen.clear()
    changed = images.copy()
    changed[0, 0, 0] ^= 1
    oof.run(changed, labels, drivers, video_ids, times)
    assert len([row for row in seen if row[0] == "train"]) == 3


def test_rejects_bad_input_and_split_video(tmp_path, monkeypatch):
    monkeypatch.setattr(oof, "DEST", tmp_path / "oof-v1")
    images, labels, drivers, video_ids, times = cohort()
    stub_train(monkeypatch, [])
    with pytest.raises(ValueError, match="images"):
        oof.run(images.astype(np.float32), labels, drivers, video_ids, times)
    with pytest.raises(ValueError, match="labels"):
        bad = labels.copy()
        bad[0] = 16
        oof.run(images, bad, drivers, video_ids, times)
    mixed = drivers.copy()
    mixed[0] = "userid99"
    with pytest.raises(ValueError, match="video driver"):
        oof.run(images, labels, mixed, video_ids, times)
    assert not (tmp_path / "oof-v1" / "hard.npz").exists()


def test_atomic_replace_uses_part(tmp_path):
    path = tmp_path / "fold-0.npz"
    oof.save_npz(path, idx=np.array([1, 2]), p=np.array([0.2, 0.3]), fingerprint=np.asarray("abc"))
    assert path.exists()
    assert not path.with_suffix(".part").exists()
    loaded = np.load(path)
    assert np.array_equal(loaded["idx"], [1, 2])
