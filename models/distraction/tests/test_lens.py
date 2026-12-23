"""Covered-lens check: a flat or fully blurred picture is covered, a dark or soft one is not."""

import cv2
import numpy as np
import pytest

from rtdms_distraction.lens import covered

RNG = np.random.default_rng(0)


def noisy(img, sd=6.0):
    return np.clip(img + RNG.normal(0, sd, img.shape), 0, 255).astype(np.uint8)


def cabin():
    """Head, shoulders, window and seat: the coarse shapes any cabin picture has."""
    g = np.full((480, 640), 60, np.uint8)
    cv2.rectangle(g, (420, 20), (620, 200), 210, -1)
    cv2.rectangle(g, (60, 60), (200, 460), 100, -1)
    cv2.ellipse(g, (320, 200), (70, 95), 0, 0, 360, 180, -1)
    cv2.ellipse(g, (320, 440), (180, 130), 0, 0, 360, 130, -1)
    return g


@pytest.mark.parametrize("level", [0, 120, 250])
def test_flat_picture_is_covered(level):
    assert covered(noisy(np.full((480, 640), level, np.float32)))


def test_hand_on_the_lens_is_covered():
    """Light still comes through a hand, but no shape does."""
    assert covered(noisy(cv2.GaussianBlur(cabin(), (0, 0), 90), 3))


def test_cabin_is_not_covered_even_at_night_or_out_of_focus():
    assert not covered(noisy(cabin()))
    assert not covered(noisy(cabin() * 0.25))
    assert not covered(noisy(cv2.GaussianBlur(cabin(), (0, 0), 8), 3))


def test_colour_frames_work():
    assert not covered(cv2.cvtColor(cabin(), cv2.COLOR_GRAY2BGR))
