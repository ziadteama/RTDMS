from types import SimpleNamespace

import numpy as np
import pytest
from texting_head_cache import check_alignment, head_row, labels


def face(pitch=10.0, yaw=-5.0):
    xy = np.column_stack([np.linspace(20, 100, 50), np.linspace(20, 100, 50)])
    return SimpleNamespace(landmarks=xy, pitch_deg=pitch, yaw_deg=yaw)


def test_alignment_rejects_mismatch():
    t = np.arange(5) * 0.2
    check_alignment(t, t.copy())
    with pytest.raises(ValueError):
        check_alignment(t + 1e-9, t)
    with pytest.raises(ValueError):
        check_alignment(t[:4], t)


def test_nan_when_no_face():
    p, y, ok = head_row(None)
    assert np.isnan(p) and np.isnan(y) and not ok


def test_angles_pass_through():
    assert head_row(face()) == (10.0, -5.0, True)
    p, _, _ = head_row(face(pitch=None))
    assert np.isnan(p)


def test_labels():
    t = np.arange(6) * 0.2
    assert labels([[0.2, 0.6, 5]], t).tolist() == [-1, 5, 5, -1, -1, -1]
