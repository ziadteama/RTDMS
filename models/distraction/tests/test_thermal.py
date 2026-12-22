import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import hybrid  # noqa: E402
import stream  # noqa: E402

from rtdms_distraction.thermal import LEVELS, LoadGovernor, Pacer  # noqa: E402


def test_heat_sheds_load_with_hysteresis():
    g = LoadGovernor()
    names = [g.update(t).name for t in (60, 71.9, 72, 77, 78, 75, 73.9, 69, 67.9, None)]
    assert names == ["normal", "normal", "warm", "warm", "hot", "hot", "warm", "warm", "normal",
                     "normal"]
    assert LoadGovernor().update(85).name == "hot"  # started hot: no step in between
    assert LoadGovernor().update(None).name == "normal"


def test_face_floor_holds_at_every_level():
    assert all(lv.max_fps >= 15 for lv in LEVELS)


@pytest.mark.parametrize("fps", [20, 18, 16])
def test_pacer_hits_the_rate_from_a_30_fps_camera(fps):
    p, rng = Pacer(), np.random.default_rng(0)
    times = np.arange(900) / 30 + rng.uniform(-0.003, 0.003, 900)
    kept = [t for t in times if p.take(t, fps)]
    assert abs(len(kept) / 30 - fps) < 0.5
    assert max(np.diff(kept)) < 0.075  # evenly spread: never two camera frames dropped in a row


def test_pacer_does_not_burst_after_a_stall():
    p = Pacer()
    assert p.take(0.0, 20)
    assert sum(p.take(5 + i / 30, 20) for i in range(30)) <= 21


def test_classifier_runs_at_its_own_rate_and_still_raises_a_call(monkeypatch):
    runs = []
    probs = np.zeros(len(hybrid.CLASSES))
    probs[hybrid.CLASSES.index("call")] = 0.9
    h = object.__new__(hybrid.Hybrid)
    h.action = lambda crop: runs.append(1) or probs
    h.ear = lambda crop: np.array([0.9])
    h.logic = hybrid.AlertLogic(alerts=("call",), use_talk=False, phone_p=hybrid.EAR_P)
    h.last, h.boxes = {}, None
    crop, lm = np.zeros((4, 4), np.uint8), np.zeros((478, 2))
    monkeypatch.setattr(hybrid, "crops", lambda g, lm: ((crop,) * 4, None, 0.0))
    onsets, first = 0, None
    for i in range(100):  # 5 s at 20 fps
        out = h.feed(i / 20, crop, lm)
        onsets += len(out["onsets"])
        if out["call"] and first is None:
            first = i / 20
    assert len(runs) == pytest.approx(5 / 0.15, abs=2)
    assert onsets == 1 and first <= 1.8  # one onset, no later than the 2 s window allows
    assert h.feed(5.0, crop, None)["face"] is False  # a lost face shows at once
    assert h.feed(5.05, crop, lm)["face"] is True  # and so does its return


def test_mesh_points_off_the_view_are_ignored():
    frame = np.zeros((10, 10, 3), np.uint8)
    stream.draw_mesh(frame, np.array([[5.0, 5.0], [-3.0, 4.0], [9.0, 9.0], [50.0, 2.0]]))
    assert frame[5, 5].any() and frame[9, 9].any() and not frame[4, 0].any()
