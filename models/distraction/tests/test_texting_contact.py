import numpy as np
import pytest
from texting_contact import contact, region


@pytest.mark.parametrize("box", [[0, 0, 0.1, 0.2], [0.9, 0.8, 1, 1], [0.4, 0.3, 0.55, 0.56]])
def test_transform(box):
    origin, side, bounds = region(box)
    assert (origin >= 0).all() and (origin + side <= [640, 480]).all()
    np.testing.assert_allclose(bounds * side + origin, np.reshape(box, (2, 2)) * [640, 480])


def test_bad_boxes():
    for box in [[0, 0, 0, 0], [0, 0, np.nan, 1], [-0.1, 0, 0.5, 0.5], [0.2, 0.3, 0.1, 0.6]]:
        assert region(box) is None


def test_distinct_fingers_and_unknown():
    box = np.array([[0.4, 0.4], [0.6, 0.6]])
    assert contact([], box) == -1
    assert contact([np.full((21, 2), np.nan)], box) == -1
    points = np.zeros((21, 2))
    points[3:5] = 0.5
    assert contact([points], box) == 0
    points[8] = 0.5
    assert contact([points], box) == 1
