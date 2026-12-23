import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from texting_review import letterbox, samples  # noqa: E402


def test_review():
    source = np.full((100, 200), 255, np.uint8)
    frame = letterbox(source, 256)
    assert frame.shape == (256, 256)
    assert not frame[:64].any() and frame[64:192].all() and not frame[192:].any()
    events = {"a": {"activity": "interacting_with_phone", "spans": [[0, 20], [60, 180]]}}
    data = {"camera.mp4": {"events": events, "split": "train"}}
    assert [r[2] for r in samples(data, "train")] == [10, 75, 135]
    assert not list(samples(data, "val"))
    with pytest.raises(ValueError):
        list(samples(data, "test"))


def test_missing_labels():
    pytest.importorskip("torch")
    from texting_spatial import encode

    labels, mask = encode(
        [{}, dict(phone=[]), dict(phone=[0.25, 0.25, 0.5, 0.5], contact=[0.25, 0.25])]
    )
    assert not mask[0].any()
    assert mask[1, 0].all() and not mask[1, 1:].any()
    assert not mask[2, 4].any()
    assert labels[2, 0, 32, 32] and labels[2, 1, 16, 16]
    with pytest.raises(ValueError):
        encode([dict(phone=[0.99, 0.99, 0.2, 0.2])])


def test_contact_and_quality():
    from rtdms_distraction.texting_decode import features

    m = np.full((5, 64, 64), -10, np.float32)
    assert features(m, -2) is None
    assert features(m, 1)["phone"] == 0
    m[0, 10, 10] = 8
    m[0, 40, 40] = 5
    m[4, 10, 10] = m[4, 40, 40] = 6
    m[1, 40, 41] = 7
    evidence = features(m, 2)
    assert evidence["contact"] > 0.99 and evidence["x"] > 0.5
    m[0, 0, 0] = np.nan
    assert features(m, 1) is None
