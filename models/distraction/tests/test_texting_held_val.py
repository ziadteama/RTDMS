import numpy as np
import texting_held_val as hv


def test_rank_ties_averaged():
    r = hv.v2.rank01([0, 0, 0, 0.5, 0.2])
    assert np.allclose(r, np.array([2, 2, 2, 5, 4]) / 5)


def row(label, cls=0.0, det=0.0, subject="a", detail="class2"):
    return {"label": label, "cls": cls, "det": det, "subject": subject, "interval_detail": detail}


def test_negative_set_composition():
    assert hv.NEG_VAL == {"no_phone", "lookalike_held", "resting_phone"}
    rows = [row(k) for k in ("held_phone", "no_phone", "lookalike_held", "resting_phone",
                             "unclear", "other")]
    assert [r["label"] for r in hv.split_rows(rows)] == [
        "held_phone", "no_phone", "lookalike_held", "resting_phone"]


def test_rank_average_skips_unclear():
    rows = [row("held_phone", 0.9, 0.0), row("no_phone", 0.1, 0.0), row("unclear", 0.5, 0.7)]
    hv.add_rank(rows)
    assert rows[2]["rank"] is None
    assert rows[0]["rank"] > rows[1]["rank"]
