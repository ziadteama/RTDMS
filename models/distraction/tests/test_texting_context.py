"""Regression checks for train-only fitting, shared features and timestamp coverage."""

import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from texting_context import fit, predict, read, select  # noqa: E402
from texting_features import Evidence, rows  # noqa: E402
from texting_pilot import Locator  # noqa: E402


def test_train_only(tmp_path):
    with pytest.raises(ValueError, match="locked"):
        list(read(tmp_path, "test"))
    x = torch.tensor([[-1.0], [1.0]] * 10)
    y = torch.tensor([0.0, 1.0] * 10)
    with pytest.raises(ValueError):
        fit(x, y - 1, 0.1)
    with pytest.raises(ValueError):
        select(x, y, np.zeros(len(y)))
    head = select(x, y, np.repeat(np.arange(10), 2))
    assert np.array_equal(predict(x.numpy(), head) >= 0.5, y.numpy().astype(bool))
    assert all(f["tpr"] == 1.0 for f in head["folds"])


def test_gaps_not_negatives():
    labels = {
        "events": {
            "a": {"activity": "writing", "spans": [[0, 2]]},
            "b": {"activity": "interacting_with_phone", "spans": [[3, 5]]},
        }
    }
    assert rows(labels, 6).tolist() == [0, 0, -1, 1, 1, -1]
    labels["events"]["a"]["spans"] = [[0, 4]]
    with pytest.raises(ValueError):
        rows(labels, 6)


def test_shared_weights():
    torch.set_num_threads(1)
    locator = Locator().eval()
    shared = Evidence().eval()
    shared.load_state_dict(locator.state_dict())
    x = torch.rand(2, 1, 176, 256)
    with torch.no_grad():
        maps = locator(x).sigmoid()
        f = shared(x)
    assert f.shape == (2, 134)
    assert torch.isfinite(f).all()
    assert torch.allclose(f[:, :2], maps.amax((2, 3)))
    # New readout considers all co-located peaks, even when the strongest phone is elsewhere.
    joint = (maps[:, 0] * torch.nn.functional.max_pool2d(maps[:, 1:], 11, 1, 5)[:, 0]).sqrt()
    assert torch.allclose(f[:, 2], joint.amax((1, 2)))


def test_probe_fails_closed():
    from rtdms_distraction.texting import EMPTY, Texting
    from rtdms_distraction.texting_context import ContextProbe

    probe = object.__new__(ContextProbe)
    probe.state = Texting(high=0.825, low=0.495)
    assert probe.step(0, None, True) == EMPTY
    assert probe.step(0.1, np.zeros((544, 800), np.uint8), True) == EMPTY
    assert probe.step(0.2, np.ones((480, 640), np.uint8), True) == EMPTY
    probe.infer = lambda _: (0.9, 0.7)
    for t in [0, 0.2, 0.4, 0.5]:
        flag, p = probe.step(t, None, True)
    assert flag is True and p == 0.9
    assert probe.step(0.55, None, False) == EMPTY
    assert probe.step(0.6, None, True) == (False, 0.9)
    probe.infer = lambda _: (0.99, 0.1)
    assert probe.step(0.75, None, True) == (False, 0.99)
    probe.infer = lambda _: 1 / 0
    assert probe.step(0.8, None, True) == EMPTY


def test_probe_checksum(tmp_path):
    from rtdms_distraction.texting_context import ContextProbe

    (tmp_path / "export.json").write_text('{"sha256":"bad"}')
    (tmp_path / "context.onnx").write_bytes(b"invalid")
    with pytest.raises(ValueError, match="checksum"):
        ContextProbe(tmp_path)
