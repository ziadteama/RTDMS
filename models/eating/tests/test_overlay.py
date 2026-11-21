import numpy as np
import pytest

from rtdms_eating.visualization.overlay import OverlayInfo, draw_overlay


@pytest.mark.parametrize("shape", [(720, 1280), (720, 1280, 3)])
def test_overlay_shape_and_missing_metrics(shape):
    image = np.zeros(shape, dtype=np.uint8)
    out = draw_overlay(
        image, "UNCERTAIN", None, None, (100, 100, 800, 700), OverlayInfo("Test", "Host", 1)
    )
    assert out.shape == (720, 1280, 3)
    assert out.dtype == image.dtype and out.any()
    assert not image.any()
