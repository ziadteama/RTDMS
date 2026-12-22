"""The shipped bite model: loads, answers as recorded, and refuses to run when it would be wrong."""

from __future__ import annotations

import shutil
from pathlib import Path

import numpy as np
import pytest

from rtdms_distraction.eating_model import load_judge

FOLDER = Path(__file__).resolve().parents[1] / "models/eating_v1"


@pytest.fixture(scope="module")
def judge():
    return load_judge(FOLDER)  # also compares the stored example


def test_empty_window_is_not_a_bite(judge):
    p = judge(np.zeros((20, 18), np.float32), [None] * 20)
    assert 0 <= p < judge.threshold


def test_only_the_newest_pictures_count_and_gaps_are_allowed(judge):
    with np.load(FOLDER / "check.npz") as d:
        x, pictures, want = d["x"], list(d["pictures"]), float(d["p"])
    assert judge(x, [None] * 4 + pictures[4:]) == pytest.approx(want, abs=1e-3)
    assert judge(x, pictures[:-8] + [None] * 8) != pytest.approx(want, abs=1e-3)


def test_wrong_window_length_raises(judge):
    with pytest.raises(ValueError):
        judge(np.zeros((19, 18), np.float32), [None] * 19)


def test_a_wrong_answer_on_the_stored_example_refuses_to_load(tmp_path):
    folder = shutil.copytree(FOLDER, tmp_path / "m")
    with np.load(folder / "check.npz") as d:
        data = dict(d)
    data["p"] = data["p"] + 0.05
    np.savez(folder / "check.npz", **data)
    with pytest.raises(RuntimeError, match="runs it wrongly"):
        load_judge(folder)
