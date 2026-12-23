import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_phone_fit as fit  # noqa: E402
from texting_phone_compare import scores  # noqa: E402
from texting_phone_memory import recent  # noqa: E402


def test_time_alignment_before_filtering(tmp_path, monkeypatch):
    times = np.array([0.5, 1.0, 1.5, 2.0])
    monkeypatch.setattr(fit, "decode", lambda v: (np.arange(4), np.array([6, 6, 5, 5]), times))
    folder = tmp_path / "phone-train"
    folder.mkdir()
    np.savez(
        folder / "v0.npz",
        source="v",
        t=times[1::2],
        label=[6, 5],
        phone=[0.3, 0.7],
        box=np.zeros((2, 4)),
    )
    x, y, p, _ = fit.load_video((0, {"file": "v"}, tmp_path))
    assert x.tolist() == [1, 3] and y.tolist() == [6, 5] and p.tolist() == [0.3, 0.7]


def test_score_shape_and_validity():
    a = np.zeros((2, 8))
    b = np.zeros((2, 1, 24, 32))
    p, q = scores((a, b))
    assert np.allclose(p, 0.25) and np.allclose(q, 0.5)
    with pytest.raises(ValueError):
        scores((a, b[:1]))
    b[0, 0, 0, 0] = np.nan
    with pytest.raises(ValueError):
        scores((a, b))


def test_phone_memory():
    q = recent(
        [0, 0.2, 0.4, 0.6, 0.8, 1.2, 1.2],
        [1, 1, 0, 1, 1, 1, 1],
        [0.8, 0, 0.8, 0.1, 0.8, 0.2, 0],
        0.2,
    )
    assert np.allclose(q, [0.8, 0.4, 0, 0.1, 0.8, 0.2, 0])
    with pytest.raises(ValueError):
        recent([], [], [], 0)


def test_joint_step(monkeypatch):
    from rtdms_distraction.texting import Texting
    from rtdms_distraction.texting_phone import PhoneTexting

    class Session:
        def run(self, _, feed):
            assert feed["grey"].shape == (1, 1, 192, 256)
            return np.zeros((1, 8)), np.zeros((1, 1, 24, 32))

    item = object.__new__(PhoneTexting)
    item.net = Session()
    item.scale = 1.0
    item.state = Texting(high=0.1, low=0.06, dwell=0.39)
    crop = np.arange(192 * 256).reshape(192, 256).astype(np.uint8)
    assert item.step(0, crop, True) == (False, 0.125)
    item.step(0.2, crop, True)
    assert item.step(0.4, crop, True) == (True, 0.125)
    assert item.step(0.6, crop, False) == (False, None)
    assert item.step(0.8, crop, True) == (False, 0.125)
    assert item.step(0.8, crop, True) == (False, None)
    assert item.step(1, np.zeros_like(crop), True) == (False, None)
    monkeypatch.setattr(
        item.net, "run", lambda *_: (np.zeros((1, 8)), np.full((1, 1, 24, 32), np.nan))
    )
    assert item.step(1.2, crop, True) == (False, None)
