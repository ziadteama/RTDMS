import numpy as np
from texting_held_replay import combine


def test_context_and_pose_preserve_unknown_and_phone_requirement():
    p = np.array([0, 0.3, 0.3, 0.3, 0.3, 0.3, 0.3])
    valid = np.array([True] * 6 + [False])
    q = np.array([1, 1, 1, 1, 0, np.nan, 1])
    gap = np.array([0, 0, np.nan, 0.8, 0, 0, 0])
    cases = combine(p, gap, valid, q)
    s, ok = cases["optional_pose_context"]
    assert ok.tolist() == [True] * 5 + [False, False]
    assert s[0] == 0
    assert s[1] > s[2] > s[3] > s[4]
    assert s[2] == cases["phone_context"][0][2]
