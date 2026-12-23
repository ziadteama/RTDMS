"""Synthetic training-path checks only."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest
import torch

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_night_runloss as runloss  # noqa: E402


def test_windows_do_not_cross_drivers_or_labels():
    ids = np.repeat([1, 2, 2, 2, 3], [3, 4, 24, 5, 6])
    labels = np.repeat([4, 4, 5, 6, 7], [3, 4, 24, 5, 6])
    clips = runloss.groups(ids, labels)
    batches = list(runloss.batches(clips))
    assert list(map(len, batches)) == [4, 1]
    items = [item for batch in batches for item in batch]
    assert sorted(map(len, items)) == [3, 4, 5, 6, 20]
    assert {(ids[i[0]], labels[i[0]]) for i in items} == set(zip(ids, labels, strict=True))
    for idx in items:
        assert np.all(np.diff(idx) == 1)
        assert len(set(ids[idx])) == len(set(labels[idx])) == 1
    with pytest.raises(ValueError):
        runloss.groups([1, 1], [4, 4])


def test_run_minimum_and_gradient():
    scores = torch.tensor([1.0, 5.0, 6.0, 4.0, 9.0, 8.0, -3.0, 7.0], requires_grad=True)
    peaks = runloss.peaks(scores, [5, 3])
    assert peaks.tolist() == [4.0, -3.0]
    peaks.sum().backward()
    assert scores.grad.tolist() == [0, 0, 0, 1, 0, 0, 1, 0]


def test_failure_restores_fit_and_excludes_holdout(monkeypatch):
    fit = runloss.fit
    original = fit.DEST, fit.build, fit.epoch
    ids = np.repeat(np.arange(1, 20), 3 * 16)
    y = np.tile(np.repeat(np.arange(16), 3), 19)
    monkeypatch.setattr(fit, "load", lambda: (ids, y, ids))

    def stop(x, y):
        assert set(x) == {d for d in range(1, 20) if (d - 1) % 5}
        assert fit.DEST.name == "runloss-v1"
        assert fit.build is not original[1] and fit.epoch is not original[2]
        raise RuntimeError("interrupted")

    monkeypatch.setattr(fit, "train", stop)
    with pytest.raises(RuntimeError, match="interrupted"):
        runloss.run(0)
    assert (fit.DEST, fit.build, fit.epoch) == original


def test_objective_matches_ce_control_and_weighted_clip_loss(monkeypatch):
    logits = torch.zeros(9, 16, requires_grad=True)
    y = torch.tensor([4, 5, 6]).repeat_interleave(3)
    weights = torch.ones(16)
    loss = runloss.objective(logits, y, weights, [3, 3, 3])
    expected = np.log(16) + 0.5 * (8 * np.log(8) + np.log(8 / 7)) / 3
    assert loss.item() == pytest.approx(expected)
    loss.backward()
    assert torch.isfinite(logits.grad).all()
    monkeypatch.setattr(runloss, "AUX_WEIGHT", 0.0)
    control = runloss.objective(logits, y, weights, [3, 3, 3])
    assert control.item() == pytest.approx(np.log(16))


def test_checkpoint_provenance_and_strict_loading(monkeypatch, tmp_path):
    path = tmp_path / "fixture.pt"
    monkeypatch.setattr(runloss, "CHECKPOINT", path)
    monkeypatch.setattr(runloss, "build", lambda pretrained: torch.nn.Linear(2, 1))
    net = torch.nn.Linear(2, 1)
    torch.save({"epoch": 5, "net": net.state_dict()}, path)
    with pytest.raises(ValueError, match="checkpoint"):
        runloss.transfer(True)
    monkeypatch.setattr(runloss, "SHA", hashlib.sha256(path.read_bytes()).hexdigest())
    assert torch.equal(net.weight, runloss.transfer(True).weight)
    torch.save({"epoch": 5, "net": {}}, path)
    monkeypatch.setattr(runloss, "SHA", hashlib.sha256(path.read_bytes()).hexdigest())
    with pytest.raises(RuntimeError, match="Missing key"):
        runloss.transfer(True)
