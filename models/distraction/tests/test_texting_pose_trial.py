import numpy as np
from texting_pose_trial import events, starts, variants


def test_arm_cannot_override_missing_face_and_image_fallback():
    base = np.array([0.81, 0.16, 0.04])
    has = np.array([True, False, True])
    valid = np.array([True, True, False])
    scores = variants(base, np.ones(3), has, valid)
    np.testing.assert_allclose(scores["paired"][0][:2], [0.9, 0.16])
    assert scores["arm"][1].tolist() == [True, False, False]
    assert all(not ok[-1] for _, ok in scores.values())


def test_no_carry_in_and_fresh_dwell_after_loss():
    t = np.arange(8) / 5
    p = np.ones(8)
    valid = np.ones(8, bool)
    valid[4] = False
    assert np.flatnonzero(starts(t, p, valid)).tolist() == [2, 7]
    video = {"events": [(0, 0.6, 0), (0.6, 1, 5), (1, 1.6, 6)]}
    rows = list(events(video, t, p, valid))
    assert [r["alerts"] for r in rows] == [1, 0, 1]
    assert rows[1]["delay"] is None


def test_unlabeled_start_does_not_become_false_alarm():
    t = np.arange(7) / 5
    rows = list(events({"events": [(0.6, 1.4, 0)]}, t, np.ones(7), np.ones(7, bool)))
    assert rows[0]["alerts"] == 0 and rows[0]["ticks"] == 4
