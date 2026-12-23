import sys
from pathlib import Path
from threading import Event

import numpy as np
import pytest

from rtdms_distraction.texting_worker import EMPTY, Worker

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_driveact import index  # noqa: E402
from texting_events import replay, summarize  # noqa: E402


def test_fusion():
    ticks = [(0, True, 0.8), (1, True, 0.9), (2, False, None), (3, True, 0.75)]
    assert replay(ticks, 1, 2, True)["alerts"] == 0
    neg = replay(ticks, 1, 3601, False)
    assert neg["alerts"] == 2
    missed = replay([], 1, 2, True)
    hit = replay(ticks, 2.25, 4, True)
    result = summarize([neg, missed, hit])
    assert result["recall"] == 0.5
    assert result["median_seconds"] == 0.75
    assert result["per_hour"] == 2
    assert summarize([missed])["per_hour"] is None
    with pytest.raises(ValueError):
        replay([(1, True, None)], 0, 2, True)


def test_busy_and_loss():
    ready = Event()

    def model(x):
        assert ready.wait(2)
        assert x.max() == 255
        return 0.9, True

    w = Worker(model)
    try:
        x = np.arange(256, dtype=np.uint8).reshape(16, 16)
        assert w.step(0, x, True, 0) == EMPTY
        job = w.job
        x[0, -1] = 0
        x[-1, -1] = 0
        assert w.step(0.11, x, True, 0.11) == EMPTY
        assert w.job is job
        assert w.step(0.12, x, False, 0.12) == EMPTY
        ready.set()
        job.result(timeout=2)
        assert w.step(0.13, x, True, 0.13) == EMPTY
        assert w.step(0.14, x, True, 0.5) == EMPTY
        assert w.step(0.6, x * 0, True, 0.6) == EMPTY
    finally:
        ready.set()
        w.close()


def test_bad_backend():
    w = Worker(lambda x: 1 / 0)
    x = np.arange(16, dtype=np.uint8).reshape(4, 4)
    try:
        w.step(0, x, True, 0)
        assert w.job.exception(timeout=2)
        assert w.step(0.11, x, True, 0.11) == EMPTY
        assert w.failed == 1
    finally:
        w.close()


def test_driveact_groups():
    import io

    class Archive:
        def open(self, path):
            header = b"participant_id,file_id,annotation_id,frame_start,frame_end,activity\n"
            body = b"1,vp1/a,1,0,4,call\n1,vp1/a,1,4,7,call\n1,vp1/a,1,9,10,call\n"
            return io.BytesIO(header + (body if "train" in path else b""))

    file = "inner_mirror/vp1/a.mp4"
    assert index(Archive(), {file})[file]["events"]["1"]["spans"] == [[0, 7], [9, 10]]
    with pytest.raises(ValueError):
        index(Archive(), set())


def test_driver_intervals():
    from texting_uncertainty import interval

    r = dict(hits=1, positives=2, false_alarms=3, negative_hours=0.5)
    assert interval([r, r]) == dict(recall=[0.5, 0.5], false_per_hour=[6.0, 6.0])
    with pytest.raises(ValueError):
        interval([r])
