"""Synthetic checks for paired base vs mined sample weights and grouped targets."""

import inspect
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_mined_fit as mined  # noqa: E402
from texting_wide_data import group  # noqa: E402


def frames(n, seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (n, 192, 256), dtype=np.uint8)


def cohort():
    labels = np.array([0, 5, 1, 6, 2, 8, 3, 7, 4, 11, 9, 15, 5, 6, 0, 1], dtype=np.int64)
    p = np.array(
        [
            0.15,
            0.10,
            0.149,
            0.101,
            0.20,
            0.00,
            0.14,
            0.50,
            0.15,
            0.09,
            0.01,
            0.30,
            0.11,
            0.10,
            0.16,
            0.02,
        ],
        dtype=float,
    )
    return frames(len(labels), 4), labels, p


def test_targets_match_group_and_texting_classes():
    labels = np.arange(16)
    got = mined.targets(labels)
    assert np.array_equal(got, group(labels))
    assert set(got[np.isin(labels, (5, 6))].tolist()) == {1, 2}
    assert not np.isin(got[~np.isin(labels, (5, 6))], (1, 2)).any()
    with pytest.raises(ValueError, match="labels"):
        mined.targets(np.array([0, 16]))


def test_class_weights_identical_and_ignore_p():
    _, labels, p = cohort()
    grouped = mined.targets(labels)
    weights = mined.class_weights(grouped)
    counts = torch.bincount(torch.as_tensor(grouped), minlength=8).float().clamp_min(1)
    expect = (len(grouped) / counts).sqrt()
    assert torch.allclose(weights, expect)
    other = mined.class_weights(mined.targets(labels.copy()))
    assert torch.equal(weights, other)
    assert p.shape == labels.shape


def test_extra_weights_base_vs_mined_boundaries():
    _, labels, p = cohort()
    grouped = mined.targets(labels)
    base = mined.extra(grouped, p, False)
    hard = mined.extra(grouped, p, True)
    assert np.array_equal(base, np.ones(len(labels), dtype=np.float32))
    pos = np.isin(grouped, mined.TEXTING)
    for i, (is_pos, score) in enumerate(zip(pos, p, strict=True)):
        want = 1.0
        if (not is_pos and score >= 0.15) or (is_pos and score <= 0.1):
            want = 2.0
        assert hard[i] == want
    # Explicit boundary rows from cohort: neg p=0.15, pos p=0.10, neg p=0.149, pos p=0.101
    assert hard[0] == 2.0 and not pos[0]
    assert hard[1] == 2.0 and pos[1]
    assert hard[2] == 1.0 and not pos[2]
    assert hard[3] == 1.0 and pos[3]


def test_normalize_weighted_sum():
    per = torch.tensor([1.0, 3.0, 2.0, 4.0])
    ones = torch.ones(4)
    assert mined.reduce(per, ones) == pytest.approx(float(per.mean()))
    extra = torch.tensor([1.0, 2.0, 1.0, 2.0])
    assert mined.reduce(per, extra) == pytest.approx((1 + 6 + 2 + 8) / 6)


def test_check_rejects_bad_images_labels_p():
    images, labels, p = cohort()
    mined.check(images, labels, p)
    with pytest.raises(ValueError, match="images"):
        mined.check(images.astype(np.float32), labels, p)
    with pytest.raises(ValueError, match="images"):
        mined.check(images[:, :100], labels, p)
    bad = labels.copy()
    bad[0] = 16
    with pytest.raises(ValueError, match="labels"):
        mined.check(images, bad, p)
    with pytest.raises(ValueError, match="p"):
        mined.check(images, labels, p[:-1])
    nan = p.copy()
    nan[0] = np.nan
    with pytest.raises(ValueError, match="p"):
        mined.check(images, labels, nan)


def test_fingerprint_changes_with_p_or_labels():
    images, labels, p = cohort()
    first = mined.fingerprint(images, labels, p)
    assert first == mined.fingerprint(images.copy(), labels.copy(), p.copy())
    changed = p.copy()
    changed[0] += 0.01
    assert mined.fingerprint(images, labels, changed) != first
    other = labels.copy()
    other[0] = 5
    assert mined.fingerprint(images, other, p) != first


def test_source_train_only_paired_recipe():
    text = (root / "scripts" / "texting_mined_fit.py").read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    assert "build(True)" in body
    assert "from texting_wide_fit import build, prepare" in text
    assert "group(labels" in body or "targets(labels)" in body
    assert "reduction=\"none\"" in body or "reduction='none'" in body
    assert "records(" not in body
    assert 'load("train")' not in body and 'load("val")' not in body
    assert "allow_test" not in body
    assert "validation" not in body
    assert "test" not in body
    doc = inspect.getdoc(mined)
    assert "fit(images, labels, p)" in doc
    assert "No val or test" in doc
    assert mined.EPOCHS == 5
    assert mined.HARD_NEG == 0.15 and mined.HARD_POS == 0.1 and mined.BOOST == 2.0
    assert mined.DEST.name == "mined-v1"
