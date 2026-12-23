import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
from texting_trial_audit import counts  # noqa: E402


def test_carry_and_fresh_in_one_call():
    r = counts(
        {"events": [(1, 3, 2)]}, np.arange(15) / 5, np.ones(15), np.arange(15) != 7, 0.25, 0.39
    )
    assert r["call_carry"] == r["call_fresh"] == r["affected"] == 1
    assert r["negative_ticks"] == 10


def test_invalid_and_positive_are_not_negative_alerts():
    r = counts(
        {"events": [(0, 1, 5), (1, 2, 6), (2, 3, 0)]},
        np.arange(15) / 5,
        np.ones(15),
        np.arange(15) < 10,
        0.25,
        0.39,
    )
    assert r["negative_ticks"] == 5
    assert r["fresh"] == r["carry"] == 0
