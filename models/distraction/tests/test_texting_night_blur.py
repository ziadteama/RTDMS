"""Synthetic checks for upper-half night blur. No real clips or training."""

import random
import sys
from pathlib import Path

import pytest
import torch
from torchvision.transforms import functional as TVF

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import texting_night_blur as blur  # noqa: E402
import texting_night_fit as fit  # noqa: E402
import texting_night_runloss as runloss  # noqa: E402
import texting_wide_fit as wide  # noqa: E402


class Seq:
    def __init__(self, values):
        self.values = list(values)
        self.i = 0

    def random(self):
        value = self.values[self.i]
        self.i += 1
        return value


def expected_blur(prepared):
    half = prepared.shape[-2] // 2
    out = prepared.clone()
    with torch.backends.cudnn.flags(benchmark=False):
        out[:, :, :half] = TVF.gaussian_blur(prepared[:, :, :half], 41, 10.0)
    return out.contiguous(memory_format=torch.channels_last)


def raw_batch(n=4, h=192, w=256):
    return (torch.arange(n * h * w) % 256).to(torch.uint8).reshape(n, h, w)


def test_forced_blur_and_skip_share_one_decision_per_batch(monkeypatch):
    raw = raw_batch()
    torch.manual_seed(0)
    prepared = wide.prepare(raw, True)
    monkeypatch.setattr(blur, "rng", Seq([0.0, 0.25]))
    torch.manual_seed(0)
    blurred = blur.prepare(raw, True)
    torch.manual_seed(0)
    skipped = blur.prepare(raw, True)
    half = prepared.shape[-2] // 2
    assert torch.equal(blurred, expected_blur(prepared))
    assert not torch.equal(blurred[:, :, :half], prepared[:, :, :half])
    assert torch.equal(skipped, prepared)
    assert blurred.dtype == prepared.dtype
    assert blurred.device == prepared.device
    assert blurred.is_contiguous(memory_format=torch.channels_last)


def test_lower_half_stays_exact_after_forced_blur(monkeypatch):
    raw = raw_batch(3)
    monkeypatch.setattr(blur, "rng", Seq([0.0]))
    torch.manual_seed(0)
    baseline = wide.prepare(raw, True)
    torch.manual_seed(0)
    got = blur.prepare(raw, True)
    half = baseline.shape[-2] // 2
    assert torch.equal(got[:, :, half:], baseline[:, :, half:])


def test_nonaugment_path_matches_original_and_skips_rng(monkeypatch):
    raw = raw_batch(2)
    monkeypatch.setattr(blur, "rng", Seq([]))
    got = blur.prepare(raw)
    assert torch.equal(got, wide.prepare(raw))
    got_false = blur.prepare(raw, False)
    assert torch.equal(got_false, wide.prepare(raw, False))


def test_blur_decision_does_not_consume_torch_rng(monkeypatch):
    raw = raw_batch(2)
    monkeypatch.setattr(blur, "rng", Seq([0.0]))
    torch.manual_seed(7)
    before = torch.random.get_rng_state()
    wide.prepare(raw, True)
    after_original = torch.random.get_rng_state()
    torch.random.set_rng_state(before)
    blur.prepare(raw, True)
    assert torch.equal(torch.random.get_rng_state(), after_original)


def test_each_fold_resets_seed_411_even_in_all_fold_run(monkeypatch):
    draws = []

    def fake_train(images, labels):
        draws.append([blur.rng.random() for _ in range(4)])
        return object()

    def fake_run(fold=None):
        picks = [fold] if fold is not None else [0, 1]
        for _ in picks:
            fit.train(None, None)
        return picks

    monkeypatch.setattr(fit, "train", fake_train)
    monkeypatch.setattr(runloss, "run", fake_run)
    blur.run(None)
    seeded = random.Random(411)
    want = [seeded.random() for _ in range(4)]
    assert draws == [want, want]
    draws.clear()
    blur.run(0)
    assert draws == [want]


def test_run_overrides_dest_and_prepare_then_restores_on_failure(monkeypatch):
    seen = {}

    def boom(fold=None):
        seen["fold"] = fold
        seen["dest"] = runloss.DEST
        seen["prepare"] = runloss.prepare
        raise RuntimeError("interrupted")

    monkeypatch.setattr(runloss, "run", boom)
    before = (runloss.DEST, runloss.prepare, fit.train)
    with pytest.raises(RuntimeError, match="interrupted"):
        blur.run(2)
    assert seen["fold"] == 2
    assert seen["dest"] == blur.DEST
    assert seen["dest"].parts[-2:] == ("night-dev", "blur-v1")
    assert seen["prepare"] is blur.prepare
    assert (runloss.DEST, runloss.prepare, fit.train) == before
    assert fit.prepare is wide.prepare


def test_cli_fold_passes_through(monkeypatch):
    seen = {}

    def fake_run(fold=None):
        seen["fold"] = fold

    monkeypatch.setattr(blur, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["texting_night_blur.py", "--fold", "3"])
    blur.main()
    assert seen["fold"] == 3
    monkeypatch.setattr(sys, "argv", ["texting_night_blur.py"])
    blur.main()
    assert seen["fold"] is None
