"""Held phone: a sustained phone near a hand alerts; a brief or resting one does not."""

import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import stream  # noqa: E402

from rtdms_distraction.held_phone import HeldPhone  # noqa: E402
from rtdms_distraction.thermal import LEVELS  # noqa: E402
from rtdms_distraction.types import Box, Detection  # noqa: E402

GRAY = np.zeros((480, 640), np.uint8)
FPS = 20


class Det:
    def __init__(self, conf=0.8):
        self.conf, self.runs = conf, 0

    def detect(self, view):
        assert view.shape == (480, 640, 3)
        self.runs += 1
        return [Detection("phone", self.conf, Box(100, 100, 140, 180)),
                Detection("drink", 0.99, Box(100, 100, 140, 180))]


def wrists(xy, conf=0.9):
    k = np.zeros((17, 3))
    k[[9, 10]] = (*xy, conf)
    return k


def play(h, seconds, start=0.0, face=True, kpts=None, call=False):
    return [h.feed(start + i / FPS, GRAY, face, kpts, call)["on"]
            for i in range(round(seconds * FPS))]


@pytest.mark.parametrize("level", LEVELS, ids=lambda lv: lv.name)
def test_alerts_within_the_window_at_every_heat_level(level):
    h = HeldPhone(Det(), level.phone_dt)
    on = play(h, 6)
    assert 1.4 <= on.index(True) / FPS <= 2.1
    assert all(on[on.index(True):])
    assert h.detector.runs == pytest.approx(6 / level.phone_dt, abs=2)


@pytest.mark.parametrize("kpts, alert", [
    (None, True),
    (wrists((120, 200)), True),
    (wrists((500, 400)), False),  # both hands seen elsewhere: the phone is resting
    (wrists((500, 400), conf=0.1), True),  # hidden hands never reject it
])
def test_resting_phone(kpts, alert):
    assert play(HeldPhone(Det()), 6, kpts=kpts)[-1] is alert


def test_low_score_and_short_use_stay_quiet():
    assert not any(play(HeldPhone(Det(0.39)), 6))
    assert any(play(HeldPhone(Det(0.41)), 6))  # our camera: a held phone often scores 0.40-0.49
    h = HeldPhone(Det(0.0))
    play(h, 5)
    h.detector.conf = 0.8
    assert not any(play(h, 1, start=5))
    h.detector.conf = 0.0
    assert not any(play(h, 5, start=6))


def test_alert_ends_after_the_phone_is_put_down():
    h = HeldPhone(Det())
    play(h, 6)
    h.detector.conf = 0.0
    on = play(h, 6, start=6)
    assert on[0] and on.index(False) / FPS < 4


def test_checks_half_as_often_until_a_phone_is_in_sight():
    h = HeldPhone(Det(0.0))
    play(h, 8)
    assert h.detector.runs == pytest.approx(8 / 0.8, abs=1)
    h.detector.conf, h.detector.runs = 0.8, 0
    on = play(h, 8, start=8)
    # the skipped checks count as "no phone": still about 2 of the last 3 s
    assert 1.4 <= on.index(True) / FPS <= 2.8
    assert h.detector.runs == pytest.approx(8 / 0.4, abs=2)


def test_no_face_is_false_and_a_long_gap_starts_over():
    h = HeldPhone(Det())
    play(h, 6)
    assert not any(play(h, 0.5, start=6, face=False))
    assert play(h, 1, start=6.5)[-1]  # short gap: still the same phone use
    assert not any(play(h, 2, start=7.5, face=False))
    assert not any(play(h, 1.4, start=9.5))


def test_looking_down_at_the_phone_keeps_the_check_going():
    body = wrists((120, 200))
    h = HeldPhone(Det())
    play(h, 1, kpts=body)
    on = play(h, 14, start=1, face=False, kpts=body)
    assert on.index(True) / FPS < 1.5  # about 2 s in total, as with a face
    assert on.index(False, on.index(True)) / FPS == pytest.approx(10, abs=0.2)  # then it stops
    assert not any(play(HeldPhone(Det()), 6, face=False, kpts=body))  # never saw a driver


def test_draws_the_phone_it_found():
    h, frame = HeldPhone(Det()), np.zeros((480, 640, 3), np.uint8)
    h.draw(frame)
    assert not frame.any()
    assert not any(play(h, 0.5))
    h.draw(frame)  # already before the alert
    assert tuple(frame[100, 120]) == (0, 0, 255)


def test_call_alert_rests_the_detector_and_starts_over():
    h = HeldPhone(Det())
    play(h, 6)
    runs = h.detector.runs
    assert not any(play(h, 3, start=6, call=True)) and h.detector.runs == runs
    assert not any(play(h, 1.4, start=9))


def test_flag_is_off_by_default():
    assert not stream.parse_args([]).held_phone
    assert stream.parse_args(["--held-phone", "--no-detect"]).held_phone
