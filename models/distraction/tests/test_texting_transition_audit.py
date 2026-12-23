"""Synthetic checks for the train-only OOF transition audit."""

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_transition_audit as audit  # noqa: E402
from texting_mined_fit import HARD_NEG, HARD_POS  # noqa: E402
from texting_phone_fit import PHONE_POS  # noqa: E402


def save_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez(path, **arrays)


def video(file, events, driver="userid01"):
    return dict(file=file, events=events, driver=driver, split="train", bytes=1)


def write_hard(folder, video_ids, times, labels, p):
    save_npz(
        folder / "oof-v1" / "hard.npz",
        video_ids=np.asarray(video_ids),
        times=np.asarray(times, float),
        labels=np.asarray(labels),
        p=np.asarray(p, float),
        fold=np.zeros(len(times), np.int64),
    )


def write_shard(folder, i, source, t, label, phone):
    save_npz(
        folder / "phone-train" / f"v{i}.npz",
        source=source,
        t=np.asarray(t, float),
        label=np.asarray(label),
        phone=np.asarray(phone, float),
        box=np.zeros((len(t), 4)),
    )


def fixture():
    videos = [
        video("a.mp4", [[0, 10, 5], [10, 18, 0]]),
        video("b.mp4", [[0, 8, 6], [4, 9, 1], [20, 56, 2], [60, 60.8, 3]]),
    ]
    # v0 texting: early 1.0, middle 5.0, late 9.0; then negative middle 14.0
    # v1: conflict 5.0, unusable long 30.0, unusable short 60.4, other texting 2.0
    video_ids = [0, 0, 0, 0, 1, 1, 1, 1]
    times = [1.0, 5.0, 9.0, 14.0, 2.0, 5.0, 30.0, 60.4]
    labels = [5, 5, 5, 0, 6, 6, 2, 3]
    p = [0.05, 0.40, 0.09, 0.20, 0.50, 0.11, 0.16, 0.01]
    shards = {
        0: ("a.mp4", [1.0, 5.0, 14.0], [5, 5, 0], [0.80, 0.10, 0.00]),
        1: ("b.mp4", [2.0, 5.0], [6, 6], [0.30, 0.90]),
    }
    return videos, video_ids, times, labels, p, shards


def bind(tmp_path, monkeypatch, videos=None, rows=None, shards=None):
    fixture_videos, video_ids, times, labels, p, default_shards = fixture()
    videos = fixture_videos if videos is None else videos
    if rows is not None:
        video_ids, times, labels, p = rows
    shards = default_shards if shards is None else shards
    seen = []

    def fake_records(split, allow_test=False):
        seen.append((split, allow_test))
        if split != "train" or allow_test:
            raise AssertionError("split")
        return videos

    monkeypatch.setattr(audit, "records", fake_records)
    write_hard(tmp_path, video_ids, times, labels, p)
    for i, (source, t, label, phone) in shards.items():
        write_shard(tmp_path, i, source, t, label, phone)
    return seen


def test_source_train_only_no_media():
    text = (root / "scripts" / "texting_transition_audit.py").read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    assert "records('train')" in body or 'records("train")' in body
    assert "records('val')" not in text and 'records("val")' not in text
    assert "records('test')" not in text and 'records("test")' not in text
    assert "allow_test" not in text
    assert "decode(" not in body
    assert "ffmpeg" not in body
    assert "cv2" not in body
    assert "negative-v1" in body and "transitions.json" in body
    assert "phone-train" in body and "hard.npz" in body
    doc = inspect.getdoc(audit)
    assert "--root" in doc and "No media, val, or test" in doc
    with pytest.raises(SystemExit) as caught:
        audit.main(["--help"])
    assert caught.value.code == 0


def test_join_edges_phone_and_keeps_conflicts(tmp_path, monkeypatch):
    seen = bind(tmp_path, monkeypatch)
    report = audit.run(tmp_path)
    assert seen == [("train", False)]
    saved = json.loads((tmp_path / "negative-v1" / "transitions.json").read_text(encoding="utf-8"))
    assert saved == report
    assert report["frames"] == 8
    assert report["conflicts"] == 1
    assert report["unusable_intervals"] == 2
    assert report["unusable_frames"] == 2
    assert report["by_action"]["5"]["frames"] == 3
    assert report["by_action"]["5"]["early"]["hard"] == 1
    assert report["by_action"]["5"]["middle"]["hard"] == 0
    assert report["by_action"]["5"]["late"]["hard"] == 1
    assert report["by_action"]["0"]["middle"]["hard"] == 1
    assert report["by_action"]["0"]["middle"]["hard_rate"] == 1.0
    assert report["edges"]["near_edge"]["frames"] == 3
    assert report["edges"]["middle"]["frames"] == 4
    assert report["phone"]["hard_positive"]["matched"] == 1
    assert report["phone"]["hard_positive"]["visible"] == 1
    assert report["phone"]["hard_positive"]["visible_rate"] == 1.0
    assert report["phone"]["other_texting"]["matched"] == 3
    assert report["phone"]["other_texting"]["visible"] == 2
    assert report["phone"]["matched"] == 5
    leftover = list((tmp_path / "negative-v1").glob("*.part"))
    assert leftover == []
    assert HARD_NEG == 0.15 and HARD_POS == 0.1 and PHONE_POS == 0.25


def test_unmatched_ticks_skip_phone_proxy(tmp_path, monkeypatch):
    bind(tmp_path, monkeypatch)
    report = audit.run(tmp_path)
    assert report["phone"]["hard_positive"]["matched"] == 1
    assert report["by_action"]["5"]["late"]["frames"] == 1


@pytest.mark.parametrize(
    "kind,match",
    [
        ("labels", "labels"),
        ("source", "source"),
        ("shard_label", "label"),
        ("video_ids", "video_ids"),
    ],
)
def test_rejects_bad_labels_or_sources(tmp_path, monkeypatch, kind, match):
    videos, video_ids, times, labels, p, shards = fixture()
    if kind == "labels":
        labels = list(labels)
        labels[0] = 0
    if kind == "video_ids":
        video_ids = list(video_ids)
        video_ids[0] = 9
    if kind == "source":
        shards = dict(shards)
        source, t, label, phone = shards[0]
        shards[0] = ("other.mp4", t, label, phone)
    if kind == "shard_label":
        shards = dict(shards)
        source, t, label, phone = shards[0]
        shards[0] = (source, t, [0, 5, 0], phone)
    bind(tmp_path, monkeypatch, videos=videos, rows=(video_ids, times, labels, p), shards=shards)
    with pytest.raises(ValueError, match=match):
        audit.run(tmp_path)
    assert not (tmp_path / "negative-v1" / "transitions.json").exists()


def test_cli_writes_under_root(tmp_path, monkeypatch):
    bind(tmp_path, monkeypatch)
    audit.main(["--root", str(tmp_path)])
    assert (tmp_path / "negative-v1" / "transitions.json").exists()
