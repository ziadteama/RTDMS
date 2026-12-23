import numpy as np
import pytest
from texting_grip import distance
from texting_grip_eval import paired
from texting_pose_trial import events


@pytest.mark.parametrize("side", [9, 10])
def test_single_wrist(side):
    k = np.zeros((17, 3))
    k[5:7] = [[60, 50, 1], [140, 50, 1]]
    k[side] = [128, 96, 0.8]
    assert distance(k, [0.45, 0.4, 0.55, 0.6]) == 0
    assert distance(k, [0.7, 0.4, 0.8, 0.6]) > 0.3
    assert np.isnan(distance(k, [0, 0, 0, 0]))
    k[side, 2] = 0.1
    assert np.isnan(distance(k, [0.45, 0.4, 0.55, 0.6]))
    assert np.isnan(distance(None, [0.45, 0.4, 0.55, 0.6]))


def test_far_wrist_missing_and_bad_face():
    p = np.full(5, 0.8)
    ok = np.array([True, True, True, False, True])
    gap = np.array([0, 0.5, np.nan, 0, -1])
    scores, valid = paired(p, gap, ok)["wrist"]
    assert valid.tolist() == [True, True, False, False, False]
    assert scores[:2].tolist() == [0.8, 0]


def test_optional_pose_never_creates_a_phone_or_overrides_invalid_input():
    p = np.array([0, 0.24, 0.24, 0.24, 0.95, 0.9, np.nan])
    gaps = np.array([0, 0, 0.8, np.nan, 0, 0, 0])
    valid = np.array([True] * 5 + [False, True])
    score, ok = paired(p, gaps, valid)["optional_pose"]
    np.testing.assert_allclose(score[:5], [0, 0.30, 0.18, 0.24, 1])
    assert ok.tolist() == [True] * 5 + [False, False]


def test_call_counts_and_carry_in_does_not():
    v = {"events": [(0, 0.8, 2), (0.8, 2, 5)]}
    t = np.arange(10) / 5
    rows = list(events(v, t, np.ones(10), np.ones(10, bool), (2, 3, 5, 6)))
    assert all(r["positive"] for r in rows)
    assert [r["alerts"] for r in rows] == [1, 0]
