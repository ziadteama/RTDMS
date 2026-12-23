"""Parity and fail-closed checks for the wide-mirror texting candidate."""

import hashlib
import sys
from pathlib import Path

import numpy as np
import pytest

from rtdms_distraction.texting import EMPTY, Texting
from rtdms_distraction.texting_wide import WideTexting, clean, predict

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from texting_smooth import ema  # noqa: E402
from texting_wide_data import clean as data_clean  # noqa: E402
from texting_wide_eval import predict as eval_predict  # noqa: E402


class Fake:
    def __init__(self, logits=None, error=None):
        self.logits = logits
        self.error = error
        self.seen = None

    def run(self, _, feeds):
        if self.error is not None:
            raise self.error
        self.seen = feeds["grey"]
        n = len(self.seen)
        if self.logits is None:
            out = np.zeros((n, 8), np.float32)
            out[:, 1] = 4
            return [out]
        return [np.broadcast_to(self.logits, (n, 8)).astype(np.float32).copy()]


def crop(seed=0):
    rng = np.random.default_rng(seed)
    return rng.integers(0, 256, (192, 256), dtype=np.uint8)


def probe(net, high=0.75, dwell=0.5, alpha=1.0):
    item = object.__new__(WideTexting)
    item.net = net
    item.state = Texting(high=high, low=high * 0.6, dwell=dwell)
    item.alpha = alpha
    item.smooth = item.seen = None
    return item


def test_clean_and_predict_parity():
    frames = np.stack([crop(1), crop(2)])
    left, right = frames.copy(), frames.copy()
    assert np.array_equal(clean(left), data_clean(right))
    assert left[0, 180, 120] == 112
    net = Fake()
    got = predict(net, frames)
    seen = net.seen.copy()
    ref = eval_predict(Fake(), frames)
    assert np.allclose(got, ref)
    expect = (data_clean(frames.copy()).astype(np.float32) / 255 - 0.45) / 0.225
    assert seen.shape == (2, 1, 192, 256)
    assert np.allclose(seen[:, 0], expect)


def test_step_matches_eval_score_and_dwell():
    net = Fake()
    item = probe(net)
    frame = crop(3)
    score = float(eval_predict(Fake(), frame[None])[0])
    flags = [item.step(t, frame, True) for t in (0.0, 0.2, 0.4, 0.5)]
    assert flags[-1] == (True, score)
    assert all(p == score for _, p in flags)


def test_resets_on_bad_input():
    item = probe(Fake())
    frame = crop(4)
    for t in (0.0, 0.2, 0.4, 0.5):
        item.step(t, frame, True)
    assert item.step(0.6, frame, False) == EMPTY
    assert item.step(0.7, frame, True) == (False, pytest.approx(item.state.score))
    assert item.step(0.8, None, True) == EMPTY
    assert item.step(0.9, np.zeros((192, 256), np.uint8), True) == EMPTY
    assert item.step(1.0, np.ones((180, 256), np.uint8), True) == EMPTY
    assert item.step(1.1, frame.astype(np.float32), True) == EMPTY
    item = probe(Fake())
    item.step(1.0, frame, True)
    assert item.step(1.0, frame, True) == EMPTY
    item.step(1.2, frame, True)
    assert item.step(1.1, frame, True) == EMPTY
    item = probe(Fake(error=RuntimeError("boom")))
    assert item.step(0.0, frame, True) == EMPTY
    bad = np.zeros((1, 8), np.float32)
    bad[0, 0] = np.nan
    item = probe(Fake(logits=bad[0]))
    assert item.step(0.0, frame, True) == EMPTY
    short = np.zeros((1, 4), np.float32)

    class Shape:
        def run(self, _, feeds):
            return [np.broadcast_to(short[0], (len(feeds["grey"]), 4)).copy()]

    with pytest.raises(ValueError, match="nonfinite"):
        predict(Shape(), frame[None])
    assert probe(Shape()).step(0.0, frame, True) == EMPTY


def replay(times, scores, valid, high, dwell):
    state = Texting(high=high, low=high * 0.6, dwell=dwell)
    return [
        state.step(float(t), bool(ok), (float(t), float(p), True))
        for t, p, ok in zip(times, scores, valid, strict=True)
    ]


def test_scores_match_replay_under_resets_and_gaps():
    rows = []
    for hot in (4.0, 0.0, 3.0, 1.0, 5.0, 2.0, 4.5, 0.5):
        row = np.zeros(8, np.float32)
        row[1] = hot
        row[0] = 1.0
        rows.append(row)
    frames = [crop(10 + i) for i in range(len(rows))]
    times = np.array([0.0, 0.2, 0.4, 0.4, 0.6, 0.86, 1.06, 1.26])
    valid = np.array([True, True, True, True, False, True, True, True])

    class Seq:
        def __init__(self):
            self.i = 0

        def run(self, _, feeds):
            n = len(feeds["grey"])
            return [np.broadcast_to(rows[self.i], (n, 8)).astype(np.float32).copy()]

    raw = []
    for frame, row, ok in zip(frames, rows, valid, strict=True):
        if ok:
            raw.append(float(predict(Fake(logits=row), frame[None])[0]))
        else:
            raw.append(0.0)
    raw = np.asarray(raw, float)
    high, dwell = 0.75, 0.5
    for alpha in (1.0, 0.5, 0.25):
        net = Seq()
        item = probe(net, high=high, dwell=dwell, alpha=alpha)
        got = []
        for i, (t, frame, ok) in enumerate(zip(times, frames, valid, strict=True)):
            net.i = i
            got.append(item.step(t, frame, bool(ok)))
        want = replay(times, ema(times, raw, valid, alpha), valid, high, dwell)
        assert len(got) == len(want)
        for (flag, score), (expect, ref) in zip(got, want, strict=True):
            assert flag is expect
            if ref is None:
                assert score is None
            else:
                assert score == pytest.approx(ref)


def test_checksum_and_no_torch(tmp_path):
    before = set(sys.modules)
    blob = b"not-an-onnx"
    path = tmp_path / "mirror.onnx"
    path.write_bytes(blob)
    digest = hashlib.sha256(blob).hexdigest()
    with pytest.raises(ValueError, match="checksum"):
        WideTexting(path, "0" * 64, 0.75, 0.5)
    from onnxruntime.capi.onnxruntime_pybind11_state import InvalidProtobuf

    with pytest.raises(InvalidProtobuf):
        WideTexting(path, digest, 0.75, 0.5)
    with pytest.raises(ValueError, match="alpha"):
        WideTexting(path, digest, 0.75, 0.5, alpha=0.0)
    with pytest.raises(ValueError, match="alpha"):
        WideTexting(path, digest, 0.75, 0.5, alpha=1.1)
    assert "torch" not in set(sys.modules) - before
