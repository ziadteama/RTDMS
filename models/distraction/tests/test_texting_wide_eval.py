"""Synthetic checks for wide texting eval timing, masks, exposure, onsets, conflicts."""

import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_events import replay, summarize  # noqa: E402
from texting_wide_eval import evaluate, summarize_video  # noqa: E402

HIGH = 0.5
DWELL = 0.4


def clock(n):
    return np.round(0.2 * np.arange(n), 10)


def clip(events, scores, valid=None, driver="d1"):
    scores = np.asarray(scores, float)
    mask = np.ones(len(scores), bool) if valid is None else np.asarray(valid, bool)
    video = dict(events=events, driver=driver, file="synthetic.mp4")
    return video, clock(len(scores)), scores, mask


def rows(events, scores, valid=None, driver="d1"):
    return summarize_video(*clip(events, scores, valid, driver), HIGH, DWELL)


def test_timing_and_positive_denominator():
    hit = rows([[0.0, 2.0, 5]], [0.9] * 10)
    assert hit[0]["delay"] == 0.4
    assert hit[0]["duration"] == 2.0 and hit[0]["ticks"] == 10
    miss = rows([[0.0, 2.0, 6]], [0.1] * 10)
    mixed = summarize(hit + miss)
    assert mixed["positives"] == 2 and mixed["hits"] == 1 and mixed["misses"] == 1
    assert mixed["recall"] == 0.5 and mixed["within_one_s"] == 0.5
    late = summarize(rows([[0.0, 2.0, 5]], [0.1] * 6 + [0.9] * 4))
    assert late["hits"] == 1 and late["recall"] == 1.0 and late["within_one_s"] == 0.0
    on_time = summarize(rows([[0.0, 2.0, 5]], [0.1] * 3 + [0.9] * 7))
    assert on_time["within_one_s"] == 1.0 and on_time["median_seconds"] == 1.0
    kept = rows([[0.0, 36.0, 5]], [0.9] * 180)
    assert len(kept) == 1 and kept[0]["positive"] and kept[0]["delay"] == 0.4
    offgrid = rows([[0.1, 1.1, 5]], [0.9] * 10)
    assert offgrid[0]["ticks"] == 5 and offgrid[0]["delay"] == pytest.approx(0.3)
    stats = evaluate(
        "val", [clip([[0.0, 1.0, 5], [1.0, 2.0, 6]], [0.9] * 5 + [0.1] * 5)], HIGH, DWELL
    )
    assert stats["hands"][5]["hits"] == 1 and stats["hands"][6]["misses"] == 1
    assert stats["stats"]["positives"] == 2 and stats["stats"]["recall"] == 0.5
    carried = evaluate("val", [clip([[1.0, 2.0, 5]], [0.9] * 10)], HIGH, DWELL)
    assert carried["stats"]["hits"] == 1 and carried["stats"]["recall"] == 1.0
    assert carried["strict_stats"]["hits"] == 0 and carried["strict_stats"]["misses"] == 1


def test_invalid_mask():
    scores = [0.9] * 10
    broken = [True, True, False, True, True, True, True, True, True, True]
    delayed = rows([[0.0, 2.0, 5]], scores, broken)
    assert delayed[0]["available"] == 9 and delayed[0]["ticks"] == 10
    assert delayed[0]["delay"] == 1.0
    dropped = [True, True, True, True, False, True, True, True, True, True]
    rearmed = rows([[0.0, 2.0, 5]], scores, dropped)
    assert rearmed[0]["alerts"] == 2 and rearmed[0]["delay"] == 0.4
    blind = rows([[0.0, 2.0, 0]], scores, [False] * 10)
    assert blind[0]["alerts"] == 0 and blind[0]["available"] == 0
    assert blind[0]["duration"] == 2.0


def test_negative_exposure_and_fp():
    quiet = rows([[0.0, 2.0, 0]], [0.1] * 10)
    assert quiet[0]["alerts"] == 0 and quiet[0]["duration"] == 2.0
    fired = rows([[0.0, 2.0, 7]], [0.9] * 10)
    stats = summarize(fired)
    assert fired[0]["positive"] is False and fired[0]["alerts"] == 1
    assert stats["false_alarms"] == 1 and stats["negative_hours"] == 2 / 3600
    assert stats["per_hour"] == 1800
    assert summarize(quiet)["per_hour"] == 0
    assert rows([[0.0, 35.0, 0]], [0.1] * 175)[0]["duration"] == 35.0
    quiet_long = rows([[0.0, 35.2, 0]], [0.1] * 176)
    assert len(quiet_long) == 1 and quiet_long[0]["alerts"] == 0
    assert quiet_long[0]["duration"] == pytest.approx(35.2)
    report = evaluate("val", [clip([[0.0, 2.0, 7]], [0.9] * 10)], HIGH, DWELL)
    assert report["false_labels"] == [7]


def test_onset_counting():
    held = rows([[0.0, 2.0, 5]], [0.9] * 10)
    assert held[0]["alerts"] == 1
    two = rows([[0.0, 4.0, 0]], [0.9] * 5 + [0.1] * 5 + [0.9] * 10)
    assert two[0]["alerts"] == 2 and two[0]["delay"] == 0.4
    hyst = rows([[0.0, 2.0, 5]], [0.9] * 5 + [0.35] * 5)
    assert hyst[0]["alerts"] == 1
    spanned = rows([[0.0, 1.0, 5], [1.0, 2.0, 6]], [0.9] * 10)
    assert spanned[0]["alerts"] == 1 and spanned[1]["alerts"] == 1
    assert spanned[1]["delay"] == 0.0
    strict = summarize_video(
        *clip([[0.0, 1.0, 5], [1.0, 2.0, 6]], [0.9] * 10), HIGH, DWELL, strict=True
    )
    assert strict[0]["alerts"] == 1 and strict[1]["alerts"] == 0


def test_conflicting_labels():
    overlap = rows([[0.0, 1.0, 5], [0.6, 1.6, 0]], [0.9] * 10)
    assert overlap[0]["ticks"] == 3 and overlap[1]["ticks"] == 3
    assert overlap[0]["delay"] == 0.4 and overlap[1]["alerts"] == 1
    buried = rows([[0.0, 1.2, 5], [0.4, 1.6, 0]], [0.1] * 2 + [0.9] * 8)
    assert buried[0]["alerts"] == 0 and buried[1]["alerts"] == 1
    full = rows([[0.0, 2.0, 5], [0.0, 2.0, 0]], [0.9] * 10)
    assert len(full) == 1 and full[0]["positive"] and full[0]["ticks"] == 0
    assert full[0]["delay"] is None


def test_negative_already_on_counts_as_false_alarm():
    scored = rows([[1.0, 2.0, 0]], [0.9] * 10)
    ticks = [(0.0, True, 0.9), (0.2, True, 0.9), (1.0, True, 0.9), (1.2, True, 0.9)]
    assert replay(ticks, 1.0, 2.0, False)["alerts"] == 1
    assert scored[0]["alerts"] == 1


def test_positive_already_on_is_a_hit():
    scored = rows([[1.0, 2.0, 5]], [0.9] * 10)
    assert scored[0]["delay"] == 0.0 and scored[0]["alerts"] == 1
    strict = summarize_video(*clip([[1.0, 2.0, 5]], [0.9] * 10), HIGH, DWELL, strict=True)
    assert strict[0]["delay"] is None and strict[0]["alerts"] == 0


def test_oversized_negative_false_alarms_are_not_dropped():
    scored = rows([[0.0, 36.0, 0]], [0.9] * 180)
    assert scored and scored[0]["alerts"] >= 1
