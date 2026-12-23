from texting_held_cv import inner_split, make_folds
from texting_label_eval import auc, evaluate

SUBJ = [str(i) for i in range(1, 13)]


def test_folds_disjoint_and_cover():
    folds = make_folds(SUBJ * 5)
    assert len(folds) == 6 and all(len(f) == 2 for f in folds)
    flat = [s for f in folds for s in f]
    assert len(flat) == len(set(flat)) and set(flat) == set(SUBJ)


def test_inner_split_no_overlap():
    for k, test in enumerate(make_folds(SUBJ)):
        train = [s for s in SUBJ if s not in test]
        tr, va = inner_split(train, k)
        assert not set(tr) & set(va) and not set(va) & set(test)
        assert set(tr) | set(va) == set(train)


def test_metric_import():
    assert auc([1.0], [0.0]) == 1.0
    rows = [{"subject": "1", "label": "held_phone", "s": 1},
            {"subject": "1", "label": "no_phone", "s": 0}]
    assert evaluate(rows, "s", {"no_phone"}, reps=5)["auc"] == 1.0
