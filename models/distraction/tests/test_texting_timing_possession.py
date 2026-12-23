import numpy as np
from texting_timing_possession import auc, classify, event_class, map_frames

VIDEOS = [
    dict(file="a/x.MP4", driver="d1", events=[[0, 10, 5], [10, 20, 2], [20, 30, 0]]),
    dict(file="b/y.MP4", driver="d2", events=[[5, 15, 6]]),
]


def fr(video, t, label):
    return dict(video=video, t=float(t), label=label)


def test_class_rules():
    assert event_class({"held_phone": 1, "no_phone": 5}) == "possession"
    assert event_class({"no_phone": 3}) == "no_possession"
    assert event_class({"no_phone": 3, "unclear": 1}) == "unknown"
    assert event_class({"lookalike_held": 1}) == "unknown"
    assert event_class({"unclear": 2}) == "unknown"
    assert event_class({}) == "unknown"


def test_mapping_half_open_and_video():
    got = map_frames(VIDEOS, [fr("a/x.MP4", 10, "held_phone"), fr("b/y.MP4", 10, "no_phone")])
    assert got == {(0, 1): {"held_phone": 1}, (1, 0): {"no_phone": 1}}
    assert map_frames(VIDEOS, [fr("a/x.MP4", 30, "no_phone")]) == {}


def test_classify_only_positive_events():
    frames = [
        fr("a/x.MP4", 3, "no_phone"),
        fr("a/x.MP4", 12, "held_phone"),
        fr("a/x.MP4", 25, "held_phone"),
    ]
    info = classify(VIDEOS, frames)
    assert set(info) == {(0, 0), (0, 1), (1, 0)}
    assert info[(0, 0)]["cls"] == "no_possession" and info[(0, 0)]["kind"] == "texting"
    assert info[(0, 1)]["cls"] == "possession" and info[(0, 1)]["kind"] == "calls"
    assert info[(1, 0)]["cls"] == "unknown"


def test_auc():
    assert auc([0.9, 0.8], [0.1, 0.2]) == 1.0
    assert auc([0.5], [0.5]) == 0.5
    assert auc([], [1]) is None
    assert np.isclose(auc([0.2, 0.9], [0.5]), 0.5)
