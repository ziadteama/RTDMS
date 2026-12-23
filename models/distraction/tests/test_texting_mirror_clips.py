"""Synthetic mirror timelines only."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_mirror_clips as clips  # noqa: E402


def install(monkeypatch, videos, times):
    def records(split):
        assert split == "train"
        return videos

    def stream(video):
        t = times[video["driver"]]
        pixels = np.arange(len(t), dtype=np.uint8)[:, None, None]
        return t, np.broadcast_to(pixels, (len(t), 192, 256))

    monkeypatch.setattr(clips, "records", records)
    monkeypatch.setattr(clips, "stream", stream)


def test_trim_overlap_and_same_label_neighbors(monkeypatch):
    events = [[0, 4, 5], [1.2, 2, 8], [4, 6, 5], [6, 7.5, 9], [8, 44, 3]]
    install(monkeypatch, [dict(driver="A", events=events)], {"A": np.arange(220) / 5})
    x, y, drivers, ids, t = clips.collect()
    expected = [3, 4, 5, *range(10, 18), *range(23, 28)]
    assert x.dtype == np.uint8 and x.shape == (16, 192, 256)
    assert x[:, 0, 0].tolist() == expected
    assert (x[:, 177:, 100:240] == 112).all()
    assert np.array_equal(t, np.array(expected) / 5)
    assert y.dtype.kind in "iu" and (y == 5).all()
    assert (drivers == "A").all()
    assert ids.tolist() == [0] * 3 + [1] * 8 + [2] * 5


def test_seeded_windows_split_at_gaps_and_video_boundaries(monkeypatch):
    videos = [dict(driver=d, events=[[0, 20, 6]]) for d in ("A", "A", "B")]
    times = np.delete(np.arange(100), 50) / 5
    install(monkeypatch, videos, {"A": times, "B": times})
    first = clips.collect(seed=15)
    second = clips.collect(seed=15)
    assert all(np.array_equal(a, b) for a, b in zip(first, second, strict=True))
    _, labels, drivers, ids, t = first
    assert not np.array_equal(t, clips.collect(seed=42)[-1])
    assert ids.tolist() == np.repeat(np.arange(6), 20).tolist()
    assert drivers.tolist() == ["A"] * 80 + ["B"] * 40
    assert (labels == 6).all()
    assert np.allclose(np.diff(t.reshape(6, 20)), 0.2)


def test_reject_empty_training_set(monkeypatch):
    install(monkeypatch, [dict(driver="A", events=[])], {"A": np.arange(5) / 5})
    with pytest.raises(ValueError, match="no training"):
        clips.collect()
