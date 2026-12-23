import sys
from pathlib import Path

import numpy as np
import pytest

from rtdms_distraction.texting import EMPTY, Texting

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from texting_raw import manifest, targets  # noqa: E402


def test_fresh_manifest(tmp_path):
    for driver in range(10):
        folder = tmp_path / f"user_id_{driver}"
        folder.mkdir()
        for block in [5, 7]:
            (folder / f"Rear_view_user_id_{driver}_NoAudio_{block}.MP4").touch()
        (folder / "labels.csv").write_text(
            "Filename,Camera View,Start Time,End Time,Label (Primary)\n"
            f"Rearview_user_id_{driver}_5,Rear View,00:00:01,00:00:02,Class 5\n"
            f"Rearview_user_id_{driver}_7,Rearview,00:00:02,00:00:04,Class 6\n"
            f"Dashboard_user_id_{driver}_5,Rearview,00:00:01,00:00:02,Class 6\n"
            ",Rearview,00:00:03,00:00:04,Class 7\n"
        )
    data = manifest(tmp_path)
    assert data == manifest(tmp_path)
    assert data["excluded"] == {"unmatched_or_ambiguous": 20}
    splits = {}
    for v in data["videos"].values():
        assert splits.setdefault(v["driver"], v["split"]) == v["split"]
        assert len(v["events"]) == 1
    assert set(splits.values()) == {"train", "val", "test"}


def test_overlap():
    assert targets([[1, 3, 6], [2, 4, 5]], np.arange(5)).tolist() == [-1, 0, -2, 1, -1]


def active():
    s = Texting()
    for t in [0, 0.18, 0.32, 0.5]:
        assert s.step(t, True, (t, 0.8, True)) == (t == 0.5, 0.8)
    return s


@pytest.mark.parametrize(
    "sample",
    [
        (0.4, 0.9, True),
        (0.7, 0.9, True),
        (0.6, None, True),
        (0.6, -1, True),
        (0.6, float("nan"), True),
        (0.6, 0.9, None),
        (0.6, 2, True),
        (0.3, 0.8, True),
    ],
)
def test_invalid(sample):
    s = active()
    assert s.step(0.6, True, sample) == EMPTY
    assert s.step(0.7, True, (0.7, 0.9, True)) == (False, 0.9)


def test_hold():
    s = active()
    assert s.step(0.6, True) == (True, 0.8)
    assert s.step(0.61, True, (0.61, 0.55, True)) == (True, 0.55)
    assert s.step(0.7, True, (0.7, 0.9, False)) == (False, 0.9)
    assert s.step(0.96, True) == EMPTY
    assert active().step(0.6, False) == EMPTY
    assert active().step(0.4, True) == EMPTY
    assert active().step(0.9, True, (0.9, 0.95, True)) == (False, 0.95)
