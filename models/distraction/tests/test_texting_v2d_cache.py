import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

pytest.importorskip("cv2")
v2d = pytest.importorskip("texting_v2d_cache")


def test_alignment_accepts_identical_clock():
    t = np.arange(0, 10, 0.2)
    v2d.check_alignment(t.copy(), t)


def test_alignment_rejects_shift_and_length():
    t = np.arange(0, 10, 0.2)
    with pytest.raises(ValueError):
        v2d.check_alignment(t + 1e-6, t)
    with pytest.raises(ValueError):
        v2d.check_alignment(t[:-1], t)


def test_max_diff():
    assert v2d.max_diff([0.1, 0.5], [0.1, 0.45]) == pytest.approx(0.05)
    assert v2d.max_diff([0.0], [0.0]) == 0.0


def test_parity_tolerance_is_strict():
    assert v2d.TOL == 0.02
    assert v2d.max_diff([0.5], [0.5 + v2d.TOL]) >= v2d.TOL


def test_done_detects_drift(tmp_path):
    t = np.arange(5) * 0.2
    v = {"file": "a.mp4"}
    path = tmp_path / "val-0.npz"
    assert not v2d.done(path, v, t, "onnx", "d")
    np.savez(path, t=t, p=np.zeros(5), source="a.mp4", backend="onnx", weights="d")
    assert v2d.done(path, v, t, "onnx", "d")
    with pytest.raises(ValueError):
        v2d.done(path, v, t, "pt", "d")
