import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).parents[1] / "scripts"))
import texting_label_eval as te  # noqa: E402


def test_auc_perfect_inverted_and_ties():
    assert te.auc([0.9, 0.8], [0.1, 0.2]) == 1.0
    assert te.auc([0.1], [0.9]) == 0.0
    assert te.auc([0.5, 0.5], [0.5, 0.5]) == 0.5
    assert np.isnan(te.auc([], [1.0]))


def test_recall_at_fpr():
    neg = [0.1, 0.2, 0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1.0]
    pos = [0.95, 0.85, 0.65, 0.05]
    assert te.threshold_at_fpr(neg, 0.1) == 1.0
    assert te.recall_at_fpr(pos, neg, 0.1) == 0.0
    assert te.recall_at_fpr(pos, neg, 0.2) == 0.25
    assert te.recall_at_fpr(pos, neg, 0.3) == 0.5
    assert te.threshold_at_fpr([0.0, 0.0], 0.1) > 0.0  # all tied: just above them


def test_console_zone_cluster_and_exclusion():
    rng = np.random.default_rng(0)
    false_box = [(500 + d, 900 + d, 620 + d, 1000 + d) for d in rng.integers(-3, 4, 30)]
    stray = [(100, 100, 200, 200)]
    zone = te.console_zone(false_box + stray, (1280, 1024))
    assert abs(zone[0] - 500) < 4 and abs(zone[3] - 1000) < 4
    assert te.in_zone((510, 905, 610, 995), zone)
    dets = [((500, 900, 620, 1000), 0.9), ((700, 300, 800, 400), 0.3)]
    assert te.max_score(dets) == 0.9
    assert te.max_score(dets, zone) == 0.3
    assert te.max_score([dets[0]], zone) == 0.0
    assert te.console_zone([], (1280, 1024)) is None


def test_evaluate_and_bootstrap():
    rows = []
    for s in "abcd":
        rows += [{"subject": s, "label": "held_phone", "x": 0.9},
                 {"subject": s, "label": "no_phone", "x": 0.1 + 0.01 * len(rows)},
                 {"subject": s, "label": "lookalike_held", "x": 0.8},
                 {"subject": s, "label": "unclear", "x": 0.5}]
    r = te.evaluate(rows, "x", {"no_phone"}, reps=50)
    assert r["n_pos"] == 4 and r["n_neg"] == 4 and r["auc"] == 1.0
    assert r["auc_ci95"] == [1.0, 1.0] and r["recall@10%fpr"] == 1.0
    r = te.evaluate(rows, "x", {"lookalike_held"}, reps=50)
    assert r["auc"] == 1.0 and r["recall@5%fpr"] == 1.0 and r["at_default"] is None
