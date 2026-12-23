import numpy as np
from texting_held_cv2 import inner_split_v2, make_folds_v2, rank01

DA = [str(i) for i in range(1, 13)]
SY = [f"userid{i}" for i in range(100, 147)]


def test_folds_cover_without_overlap():
    folds = make_folds_v2(DA, SY)
    flat = [k for f in folds for k in f]
    assert len(flat) == len(set(flat)) == 12 + 47
    assert set(flat) == {f"da:{s}" for s in DA} | {f"sy:{s}" for s in SY}
    assert all(sum(k.startswith("da") for k in f) == 2 for f in folds)
    assert {len([k for k in f if k.startswith("sy")]) for f in folds} == {7, 8}


def test_same_raw_id_in_two_datasets_stays_separate():
    folds = make_folds_v2(["1"], ["1"], n_folds=1)
    assert sorted(folds[0]) == ["da:1", "sy:1"]


def test_inner_split_disjoint_and_nonempty():
    folds = make_folds_v2(DA, SY)
    for k, test in enumerate(folds):
        tr = [s for s in [f"da:{x}" for x in DA] + [f"sy:{x}" for x in SY] if s not in test]
        fit, val = inner_split_v2(tr, k)
        assert val and not set(fit) & set(val) and not set(val) & set(test)
        assert set(fit) | set(val) == set(tr)


def test_inner_split_single_dataset():
    fit, val = inner_split_v2([f"sy:{x}" for x in SY[:20]], 0)
    assert val and all(v.startswith("sy") for v in val)


def test_rank01_ties():
    assert np.allclose(rank01([1, 1, 3]), [1.5 / 3, 1.5 / 3, 1.0])
