"""Offline tests for the separate, provisional mirror localization experiment."""

import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from texting_calibrate import calibrate  # noqa: E402
from texting_mirror_replay import evidence, score  # noqa: E402
from texting_pilot import measure, preprocess, shift, targets  # noqa: E402


def test_marks():
    mark = [102, 55, 125, 73, 104, 65]
    y = targets(mark)
    assert y.shape == (2, 44, 64)
    stats = measure([y, targets([])], [mark, []])
    assert stats["both"] == 1 and stats["auc"] == 1
    assert evidence(y) > 0.9
    y[1] = 0
    y[1, -1, -1] = 1
    assert evidence(y) == 0
    y[0, 0, 0] = np.nan
    assert evidence(y) is None
    with pytest.raises(ValueError):
        targets([0, 0, 30, 30, 33, 20])


def test_geometry():
    with pytest.raises(ValueError):
        preprocess(np.zeros((480, 640), np.uint8))
    a = np.zeros((1024, 1280), np.uint8)
    b = a.copy()
    b[:480, :] = 255
    assert np.array_equal(preprocess(a), preprocess(b))
    out = shift(torch.ones(2, 1, 10, 10), -1, 2, 0)
    assert not out[:, :, -1, :].any() and not out[:, :, :2, :2].any()
    assert out.sum().item() == 144


def test_calibration_no_weight_changes():
    net = torch.nn.Sequential(torch.nn.BatchNorm2d(1, momentum=0.01))
    net[0].running_mean.fill_(100)
    before = [p.detach().clone() for p in net.parameters()]
    x = torch.arange(32.0).view(8, 1, 2, 2)
    calibrate(net, x)
    assert not net.training and not net[0].training
    assert net[0].running_mean.item() == 15.5
    assert torch.allclose(net(x).mean(), torch.tensor(0.0), atol=1e-5)
    assert all(torch.equal(a, b) for a, b in zip(before, net.parameters(), strict=True))


def test_continuous():
    video = {
        "events": {
            "a": dict(activity="sitting_still", spans=[[0, 8]]),
            "b": dict(activity="interacting_with_phone", spans=[[8, 21]]),
        }
    }
    stamps = np.arange(22) / 10
    rows = score(video, stamps, [(i, 0.95) for i in range(21)])
    assert rows[0]["alerts"] == 1 and rows[1]["alerts"] == 0
    rows = score(video, stamps, [(i, None if i == 8 else 0.95) for i in range(21)])
    assert rows[1]["alerts"] == 1 and rows[1]["available"] == 12
    video["events"]["a"]["spans"] = [[0, 10]]
    with pytest.raises(ValueError):
        score(video, stamps, [(0, None)])
