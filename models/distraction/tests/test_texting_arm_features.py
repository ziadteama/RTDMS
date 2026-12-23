"""Synthetic pose head and geometry checks."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root / "src")]
import texting_arm_features as arms  # noqa: E402


def points():
    k = np.zeros((17, 3), dtype=np.float32)
    k[5:11, :2] = [[80, 60], [120, 60], [80, 100], [120, 100], [100, 100], [100, 80]]
    k[5:11, 2] = 0.5
    return k


def test_normalized_and_translation_invariant():
    k = points()
    x = arms.features(k)
    assert x.dtype == np.float32 and x.shape == (13,)
    np.testing.assert_allclose(x[:6], [-0.5, 1, 0, 1, 0, 1])
    assert x[11] == 1 and x[12] == 0.5
    k[:, :2] = k[:, :2] * 0.5 + 30
    np.testing.assert_allclose(arms.features(k), x)


@pytest.mark.parametrize("index,axis,value", [(5, 2, 0.49), (6, 0, 91), (5, 0, 1), (6, 1, 190)])
def test_requires_both_shoulders(index, axis, value):
    k = points()
    k[index, axis] = value
    assert arms.features(k) is None


def test_same_side_chain_and_mask():
    k = points()
    k[9, 0] = 254
    x = arms.features(k)
    assert not x[:6].any() and x[11] == 1 and x[12] == 0
    k[8, 2] = 0.49
    assert arms.features(k) is None


def test_cpu_letterbox_and_invalid_cases(monkeypatch):
    raw = np.zeros((1, 56, 2100), dtype=np.float32)

    def run(_, inputs):
        assert inputs["image"].shape == (1, 3, 320, 320)
        return [raw]

    def session(path, options, providers):
        assert options.intra_op_num_threads == 2
        assert providers == ["CPUExecutionProvider"]
        return SimpleNamespace(get_inputs=lambda: [SimpleNamespace(name="image")], run=run)

    monkeypatch.setattr(arms.ort, "InferenceSession", session)
    model = arms.ArmFeatures("fake.onnx")
    gray = np.zeros((192, 256), dtype=np.uint8)
    assert model.extract(gray) is None
    k = points()
    k[:, :2] = k[:, :2] * 1.25 + [0, 40]
    raw[0, :5, 0] = [125, 140, 100, 120, 0.9]
    raw[0, 5:, 0] = k.ravel()
    np.testing.assert_allclose(model.extract(gray), arms.features(points()))
    assert model.extract(gray.astype(float)) is None
    assert model.extract(gray.T) is None
    assert model.extract(None) is None
    raw[0, :5, 1] = [270, 140, 60, 120, 0.9]
    assert model.extract(gray) is None
    raw[0, 4, 1] = 0
    raw[0, 20, 0] = np.nan
    assert model.extract(gray) is None
