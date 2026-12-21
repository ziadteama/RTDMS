"""EatingLive reuses the drinking check's geometry and never runs when drinking skipped."""

import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import eating_live  # noqa: E402


class FakeModel:
    def __init__(self, probs):
        self.probs, self.calls = probs, 0

    def __call__(self, crop):
        assert crop.shape == (128, 128)
        self.calls += 1
        return dict(self.probs)


def make(probs, monkeypatch, tmp_path):
    monkeypatch.setattr(eating_live, "EatMouthModel", lambda folder: FakeModel(probs))
    held = SimpleNamespace(last_pose=-1.0, kp=None, hand=None, near=False)
    return eating_live.EatingLive(tmp_path, held=held), held


def step(live, held, t, near, gray):
    held.last_pose, held.near = t, near
    held.hand = ((np.array([100.0, 100.0]), 80.0)) if near else None
    return live.feed(t, gray, None, phone_on=False)


def test_two_bites_from_held_geometry(monkeypatch, tmp_path):
    live, held = make({"food": 0.9, "cup": 0.05, "empty": 0.05}, monkeypatch, tmp_path)
    gray = np.zeros((480, 640), np.uint8)
    t, out = 0.0, None
    for _visit in range(2):
        for _ in range(6):
            out = step(live, held, t, True, gray)
            t += 0.15
        for _ in range(12):
            out = step(live, held, t, False, gray)
            t += 0.15
    assert out["eating"] and out["bites"] == 2
    assert live.model.calls == 12  # model only on hand-at-mouth samples


def test_skips_frames_where_drinking_did_not_sample(monkeypatch, tmp_path):
    live, held = make({"food": 0.9, "cup": 0.0, "empty": 0.1}, monkeypatch, tmp_path)
    held.last_pose = 0.0
    out = live.feed(0.05, np.zeros((10, 10), np.uint8), None, phone_on=False)
    assert live.model.calls == 0 and out["eating"] is False


def test_cup_visits_are_sips(monkeypatch, tmp_path):
    live, held = make({"food": 0.1, "cup": 0.85, "empty": 0.05}, monkeypatch, tmp_path)
    gray = np.zeros((480, 640), np.uint8)
    t, out = 0.0, None
    for _ in range(3):
        for _ in range(6):
            step(live, held, t, True, gray)
            t += 0.15
        for _ in range(12):
            out = step(live, held, t, False, gray)
            t += 0.15
    assert not out["eating"] and out["last_sip"] is not None and out["bites"] == 0
