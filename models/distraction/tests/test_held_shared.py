"""held_live.HeldLive: default path unchanged (held_food3), shared path = P(cup) only, and the
shared probabilities are reused by eating_live (one inference for both)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import eating_live  # noqa: E402
import held_live  # noqa: E402

from rtdms_distraction.pose import Person  # noqa: E402
from rtdms_distraction.types import Box  # noqa: E402

HELD = Path(__file__).resolve().parents[1] / "models" / "held_v1"


class FakePose:
    def __init__(self, *a, **k):
        kp = np.zeros((17, 3))
        kp[:, 2] = 0.9
        kp[0] = (100, 100, 0.9)  # nose
        kp[8] = (150, 200, 0.9)  # right elbow
        kp[10] = (105, 125, 0.9)  # right wrist, at the mouth
        kp[7, 2] = kp[9, 2] = 0.0  # left arm not seen
        self.person = Person(Box(40, 40, 200, 300), 0.9, kp)

    def detect(self, img):
        return [self.person]


def face():
    lm = np.zeros((478, 2))
    lm[10], lm[152] = (100, 60), (100, 140)  # face height 80
    lm[13] = lm[14] = (100, 120)  # mouth
    return lm


class Counting:
    def __init__(self, probs):
        self.probs, self.calls = probs, 0

    def __call__(self, crop):
        self.calls += 1
        return dict(self.probs)


def feed_n(held, n, gray, eat=None):
    out = e = None
    for i in range(n):
        t = i * 0.2
        out = held.feed(t, gray, face(), None, False)
        if eat is not None:
            e = eat.feed(t, gray, None, False)
    return out, e


def test_default_path_still_uses_held_food3(monkeypatch):
    monkeypatch.setattr(held_live, "PoseEstimator", FakePose)
    held = held_live.HeldLive(HELD)
    assert held.shared is None and held.model is not None
    out, _ = feed_n(held, 3, np.zeros((480, 640), np.uint8))
    assert out["near"] and held.probs is None  # real ONNX ran; nothing shared


def test_shared_mode_counts_only_cups(monkeypatch):
    monkeypatch.setattr(held_live, "PoseEstimator", FakePose)
    food = Counting({"food": 0.95, "cup": 0.03, "empty": 0.02})
    held = held_live.HeldLive(HELD, shared=food, p_cup=0.5)
    assert held.model is None
    out, _ = feed_n(held, 6, np.zeros((480, 640), np.uint8))
    assert out["near"] and not out["eating_drinking"]  # food is not drinking any more
    cup = Counting({"food": 0.05, "cup": 0.9, "empty": 0.05})
    held = held_live.HeldLive(HELD, shared=cup, p_cup=0.5)
    out, _ = feed_n(held, 6, np.zeros((480, 640), np.uint8))
    assert out["eating_drinking"] and out["kind"] == "drinking"


def test_eating_reuses_the_shared_inference(monkeypatch, tmp_path):
    monkeypatch.setattr(held_live, "PoseEstimator", FakePose)
    model = Counting({"food": 0.9, "cup": 0.05, "empty": 0.05})
    held = held_live.HeldLive(HELD, shared=model, p_cup=0.5)
    eat = eating_live.EatingLive(tmp_path, held=held)
    _, e = feed_n(held, 6, np.zeros((480, 640), np.uint8), eat)
    assert model.calls == 6  # one inference per sample, not two
    assert e["probs"]["food"] == 0.9 and e["near"]
