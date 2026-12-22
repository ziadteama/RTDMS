"""The slow checks run beside the camera loop, never in front of it."""

import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import stream  # noqa: E402

from rtdms_distraction.detector import input_size, letterbox, wide_weights  # noqa: E402
from rtdms_distraction.thermal import LEVELS  # noqa: E402

RES = SimpleNamespace(view=np.zeros((480, 640), np.uint8), face=None)


class Hybrid:
    def __init__(self):
        self.go, self.times, self.error = threading.Event(), [], None

    def feed(self, t, gray, lm):
        assert self.go.wait(5)
        if self.error:
            raise self.error
        self.times.append(t)
        return {"call": True, "texting": False, "ear": None, "onsets": [], "t": t}


@pytest.fixture
def checks():
    c = stream.Checks(Hybrid(), None, None, None)
    yield c
    c.hybrid.go.set()
    c.close()


def test_camera_loop_never_waits_and_skips_frames_meanwhile(checks):
    t0 = time.perf_counter()
    assert all(checks.feed(i / 20, RES, LEVELS[0]) == (None, None, None) for i in range(5))
    assert time.perf_counter() - t0 < 1
    checks.hybrid.go.set()
    checks.job.result(5)
    hy, held, phone = checks.feed(0.25, RES, LEVELS[1])
    assert hy["t"] == 0 and held is None and phone is None
    checks.job.result(5)
    assert checks.hybrid.times == [0, 0.25] and checks.hybrid.dt == LEVELS[1].action_dt


def test_a_failing_check_stops_the_pipeline(checks):
    checks.hybrid.error = ValueError("broken")
    checks.hybrid.go.set()
    checks.feed(0, RES, LEVELS[0])
    checks.job.exception(5)
    with pytest.raises(ValueError, match="broken"):
        checks.feed(0.05, RES, LEVELS[0])


def test_a_hanging_check_stops_the_pipeline(checks, monkeypatch):
    checks.feed(0, RES, LEVELS[0])
    monkeypatch.setattr(checks, "STUCK_S", 0)
    time.sleep(0.02)
    with pytest.raises(RuntimeError, match="hang"):
        checks.feed(0.05, RES, LEVELS[0])


# --- 4:3 models (scripts/ncnn_wide.py) --------------------------------------------

@pytest.mark.parametrize("weights, square, wide", [
    ("models/det_v2d_ir_512_ncnn_model", 512, (512, 384)),
    ("models/det_v2d_ir_512_det_aciq_mixed_ncnn_model", 512, (512, 384)),  # the Pi's
    ("models/yolo26n_pose_320_ncnn_model", 320, (320, 256)),
])
def test_wide_models_are_used_for_4_3_views_only(weights, square, wide):
    from rtdms_distraction.config import resolve_path

    assert wide_weights(weights, 480, 640) == wide_weights(weights, 640, 640) == weights
    assert wide_weights("models/none", 640, 480) == "models/none"
    assert input_size(resolve_path(weights), square) == square
    picked = Path(wide_weights(weights, 640, 480))
    assert picked.name == "wide" and input_size(picked, square) == wide


def test_letterbox_4_3():
    img, r, px, py = letterbox(RES.view[..., None].repeat(3, 2), (320, 256))
    assert img.shape == (256, 320, 3) and (r, px, py) == (0.5, 0, 8)
    assert (img[:8] == 114).all() and (img[8:248] == 0).all()


@pytest.mark.parametrize("weights, n, h", [
    ("models/det_v2d_ir_512_ncnn_model", 512, 384),
    ("models/det_v2d_ir_512_det_aciq_mixed_ncnn_model", 512, 384),
    ("models/yolo26n_pose_320_ncnn_model", 320, 256),
])
def test_wide_model_boxes_sit_where_the_square_ones_do(weights, n, h):
    """Every anchor's box centre stays within one grid cell, on all three grids."""
    ncnn = pytest.importorskip("ncnn")
    rng = np.random.default_rng(0)
    view = np.repeat(rng.integers(0, 255, (12, 16, 1), np.uint8), 3, 2).repeat(40, 0).repeat(40, 1)
    out = []
    for folder, size in ((weights, n), (wide_weights(weights, 640, 480), (n, h))):
        net = ncnn.Net()
        d = Path(__file__).resolve().parents[1] / folder
        net.load_param(str(d / "model.ncnn.param"))
        net.load_model(str(d / "model.ncnn.bin"))
        img = letterbox(view, size)[0]
        mat = ncnn.Mat.from_pixels(img, ncnn.Mat.PixelType.PIXEL_BGR2RGB, *img.shape[1::-1])
        mat.substract_mean_normalize([], [1 / 255.0] * 3)
        ex = net.create_extractor()
        ex.input("in0", mat)
        out.append(np.array(ex.extract("out0")[1])[:2])  # centre x, y
    i = j = 0
    pad = (n - h) // 2
    for s in (8, 16, 32):
        w, rows = n // s, h // s
        a = out[0][:, i:i + w * w].reshape(2, w, w)
        b = out[1][:, j:j + w * rows].reshape(2, rows, w)
        i, j = i + w * w, j + w * rows
        a = a[:, pad // s:pad // s + rows] - np.array([0, pad])[:, None, None]
        assert np.median(np.abs(a - b)) < s
