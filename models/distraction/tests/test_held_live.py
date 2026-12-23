"""Drinking check: a cup at the mouth alerts; a bare hand or a phone does not."""

import sys
from collections import deque
from pathlib import Path

import numpy as np
import pytest

DIST = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(DIST / "scripts"))
held_live = pytest.importorskip("held_live")


class _Pose:
    def __init__(self, wrist):
        self.kpts = np.zeros((17, 3))
        self.kpts[9] = (*wrist, 0.9)

    def detect(self, _):
        return [self]


def make(monkeypatch, cup_scores, wrist=(320, 260)):
    h = held_live.HeldLive.__new__(held_live.HeldLive)
    h.pose, h.fit, h.phone_veto, h.p_object = _Pose(wrist), {}, True, 0.7
    h.pose_dt, h.last_pose, h.last_mesh, h.kp, h.hand = 0.15, -1e9, None, None, None
    h.window, h.on, h.kind, h.state = deque(maxlen=held_live.WIN), False, None, {}

    class Net:
        calls = 0

        def setInput(self, x):
            assert x.shape == (1, 3, 128, 128)

        def forward(self):
            Net.calls += 1
            return np.array([[cup_scores[Net.calls % 2], 0.0]])

    h.model = Net()
    monkeypatch.setattr(held_live, "driver_person", lambda people, _: people[0])
    return h


def play(h, n=6, phone_on=False, sip=(1.0,)):
    lm = np.zeros((478, 2))
    lm[10], lm[152], lm[13], lm[14] = (320, 150), (320, 270), (320, 238), (320, 242)
    gray = np.zeros((480, 640), np.uint8)
    return [h.feed(i * 0.2, gray, lm, None, phone_on, sip[i % len(sip)]) for i in range(n)]


@pytest.mark.parametrize("scores", [(0.9, 0.1), (0.1, 0.9)])
def test_cup_in_either_crop_alerts_once(monkeypatch, scores):
    out = play(make(monkeypatch, scores))
    assert out[-1]["eating_drinking"] and out[-1]["kind"] == "drinking"
    assert [x for o in out for x in o["onsets"]] == ["drinking"]


def test_hot_pi_samples_slower_and_needs_two_hits(monkeypatch):
    h = make(monkeypatch, (0.9, 0.9))
    assert [o["eating_drinking"] for o in play(h, 3)] == [False, False, True]
    h = make(monkeypatch, (0.9, 0.9))
    h.pose_dt = 0.25
    assert [bool(o["onsets"]) for o in play(h, 5)] == [False, False, True, False, False]


def test_empty_hand_phone_and_far_hand_stay_quiet(monkeypatch):
    assert not play(make(monkeypatch, (0.6, 0.6)))[-1]["eating_drinking"]
    assert not play(make(monkeypatch, (0.9, 0.9)), phone_on=True)[-1]["eating_drinking"]
    assert not play(make(monkeypatch, (0.9, 0.9), wrist=(20, 470)))[-1]["eating_drinking"]


def test_the_action_classifier_must_agree(monkeypatch):
    # empty hand on the ear, first Pi run: cup model 0.71-0.92, drinking score 0.02-0.04
    cup = (0.92, 0.92)
    assert not any(o["eating_drinking"] for o in play(make(monkeypatch, cup), 12, sip=(0.04,)))
    assert not any(o["eating_drinking"] for o in play(make(monkeypatch, cup), 12, sip=(None,)))
    # one look in five is enough: a cup hides the face now and then
    assert play(make(monkeypatch, cup), 12, sip=(0.9, None, 0.1, 0.1, 0.1))[-1]["eating_drinking"]


def test_a_sure_action_classifier_alerts_without_a_cup(monkeypatch):
    # tilted bottle, live 23 Dec 2026: cup model 0.05-0.5, drinking score 0.8-1.0
    def on(n=20, **kw):
        wrist = kw.pop("wrist", (320, 260))
        out = play(make(monkeypatch, (0.2, 0.2), wrist), n, **kw)
        return [o["eating_drinking"] for o in out]

    got = on(sip=(0.9,))
    assert got.index(True) == 10 and all(got[10:])  # after 2 s, one alert that stays
    assert on(sip=(0.9, None))[-1]  # the bottle hides the face now and then
    assert not any(on(sip=(0.9, 0.9, 0.9, 0.5)))  # not steady
    assert not any(on(sip=(0.6,)))  # not sure
    assert not any(on(sip=(0.9,) + (None,) * 19))  # one look, then no face
    assert not any(on(sip=(0.9,), phone_on=True))
    assert not any(on(sip=(0.9,), wrist=(20, 470)))
    assert not any(on(sip=(held_live.SIP_P,)))  # stream.py without the action classifier


def test_a_sure_alert_ends_with_the_sip(monkeypatch):
    h = make(monkeypatch, (0.2, 0.2))
    got = [o["eating_drinking"] for o in play(h, 30, sip=(0.9,) * 15 + (0.0,) * 15)]
    assert got[14] and not got[-1]


def test_shipped_params_name_a_cup_model():
    import json

    cv2 = pytest.importorskip("cv2")
    folder = DIST / "models/held_v1"
    model = folder / json.loads((folder / "held_params.json").read_text())["file"]
    if not model.is_file():
        pytest.skip("weights not present")
    net = cv2.dnn.readNetFromONNX(str(model))
    net.setInput(held_live.crop_input(np.zeros((128, 128), np.uint8)))
    assert net.forward().size == 2  # cup_bottle, other
