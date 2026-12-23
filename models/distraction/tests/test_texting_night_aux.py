"""Synthetic checks for the night auxiliary BCE wrapper. No real clips or training."""

import sys
from pathlib import Path

import numpy as np
import pytest
import torch
from torch.nn import functional as F

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_night_aux as aux  # noqa: E402
import texting_night_fit as fit  # noqa: E402
import texting_wide_fit as wide  # noqa: E402


def ref_margin(row):
    pos = np.logaddexp(row[4], row[5])
    others = [row[i] for i in range(16) if i not in (4, 5)]
    neg = others[0]
    for value in others[1:]:
        neg = np.logaddexp(neg, value)
    return pos - neg


def test_margin_matches_logaddexp_and_stays_finite():
    rng = np.random.default_rng(0)
    mild = rng.normal(size=(5, 16)).astype(np.float32)
    extreme = np.array(
        [
            [1000.0] * 16,
            [-1000.0] * 16,
            [80.0 if i in (4, 5) else -80.0 for i in range(16)],
            [-80.0 if i in (4, 5) else 80.0 for i in range(16)],
        ],
        dtype=np.float32,
    )
    logits = torch.from_numpy(np.concatenate([mild, extreme], axis=0))
    got = aux.margin(logits)
    assert got.dtype == torch.float32
    assert torch.isfinite(got).all()
    expect = torch.tensor([ref_margin(row) for row in logits.numpy()], dtype=torch.float32)
    assert torch.allclose(got, expect, atol=1e-4, rtol=1e-4)
    equal = aux.margin(torch.full((1, 16), 1000.0))
    want = torch.tensor([np.log(2.0 / 14.0)], dtype=torch.float32)
    assert torch.allclose(equal, want, atol=1e-4, rtol=1e-4)


def test_targets_mark_class_four_and_five_only():
    y = torch.arange(16)
    got = aux.targets(y)
    assert got.dtype == torch.float32
    want = torch.zeros(16, dtype=torch.float32)
    want[4] = 1
    want[5] = 1
    assert torch.equal(got, want)
    assert torch.equal(aux.targets(y.numpy()), want)


def test_aux_loss_is_float32_bce_with_pos_weight_four():
    logits = torch.linspace(-3, 3, 32, dtype=torch.float32).reshape(2, 16)
    y = torch.tensor([4, 0])
    loss = aux.aux_loss(logits, y)
    score = aux.margin(logits)
    want = aux.targets(y)
    expect = F.binary_cross_entropy_with_logits(
        score, want, pos_weight=torch.tensor(4.0, dtype=torch.float32)
    )
    assert loss.dtype == torch.float32
    assert torch.allclose(loss, expect)
    half = torch.float16
    mixed = aux.aux_loss(logits.to(half), y)
    assert mixed.dtype == torch.float32
    assert torch.isfinite(mixed)


def test_aux_gradient_is_finite_and_moves_texting_logits():
    logits = torch.zeros(2, 16, dtype=torch.float32, requires_grad=True)
    y = torch.tensor([4, 1])
    loss = aux.aux_loss(logits, y)
    loss.backward()
    assert logits.grad is not None
    assert torch.isfinite(logits.grad).all()
    assert logits.grad[0, 4] < 0
    assert logits.grad[0, 5] < 0
    assert logits.grad[1, 4] > 0
    assert logits.grad[1, 5] > 0


def test_combined_loss_keeps_smoothed_weighted_ce():
    logits = torch.randn(4, 16, dtype=torch.float32)
    y = torch.tensor([0, 4, 5, 9])
    weights = torch.linspace(0.5, 2.0, 16)
    ce = F.cross_entropy(logits, y, weight=weights, label_smoothing=0.02)
    total = ce + aux.aux_loss(logits, y)
    assert torch.allclose(total - aux.aux_loss(logits, y), ce)
    text = Path(aux.__file__).read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    wide_epoch = Path(wide.__file__).read_text(encoding="utf-8")
    assert "label_smoothing=0.02" in body
    assert "weight=weights" in body
    assert "split(80)" in body
    assert "prepare(x[idx].cuda(), True)" in body
    assert 'autocast("cuda", dtype=torch.float16)' in body
    assert "split(80)" in wide_epoch
    assert "ce.float() + aux_loss" in body
    assert aux.DEST.parts[-2:] == ("night-dev", "aux-v1")
    assert fit.DEST.parts[-2:] == ("night-dev", "fit-v1")


def test_run_overrides_dest_and_epoch_then_restores(monkeypatch):
    seen = {}

    def fake_run(fold=None):
        seen["fold"] = fold
        seen["dest"] = Path(fit.DEST)
        seen["epoch"] = fit.epoch
        return [{"fold": fold}]

    monkeypatch.setattr(fit, "run", fake_run)
    before = (fit.DEST, fit.epoch)
    reports = aux.run(2)
    assert reports == [{"fold": 2}]
    assert seen["fold"] == 2
    assert seen["dest"] == aux.DEST
    assert seen["epoch"] is aux.epoch
    assert (fit.DEST, fit.epoch) == before


def test_run_restores_when_fit_fails(monkeypatch):
    def boom(_fold=None):
        raise RuntimeError("fit")

    monkeypatch.setattr(fit, "run", boom)
    before = (fit.DEST, fit.epoch)
    with pytest.raises(RuntimeError, match="fit"):
        aux.run(None)
    assert (fit.DEST, fit.epoch) == before


def test_cli_fold_passes_through(monkeypatch):
    seen = {}

    def fake_run(fold=None):
        seen["fold"] = fold

    monkeypatch.setattr(aux, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["texting_night_aux.py", "--fold", "3"])
    aux.main()
    assert seen["fold"] == 3
    monkeypatch.setattr(sys, "argv", ["texting_night_aux.py"])
    aux.main()
    assert seen["fold"] is None
