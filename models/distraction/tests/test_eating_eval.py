"""eating/eval_events.py replay + scoring on a synthetic trace (no models, no video)."""

import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "eating"))

import eval_events as E  # noqa: E402

from rtdms_distraction.config import ChewingConfig  # noqa: E402
from rtdms_distraction.eating import EatingParams  # noqa: E402


def trace(visits, duration=120.0):
    """visits: (start_s, kind) with kind 'food' / 'cup'; 1 s at the mouth each."""
    samples = []
    for t in np.arange(0, duration, 0.15):
        v = next((k for s, k in visits if s <= t < s + 1.0), None)
        if v == "food":  # the drinking model also sees "an object" here (food counts)
            samples.append((t, 1, 0.9, 0.05, 0.05, 0.95))
        elif v == "cup":
            samples.append((t, 1, 0.05, 0.9, 0.05, 0.95))
        else:
            samples.append((t, 0, np.nan, np.nan, np.nan, np.nan))
    return dict(frames=np.zeros((0, 4)), samples=np.array(samples), duration=duration)


def run(tr, gt):
    rep = E.replay(tr, EatingParams(), 0.5, ChewingConfig())
    return rep, E.score(rep, gt, tr["duration"])


def test_eating_caught_and_drinking_overlap_removed():
    tr = trace([(10, "food"), (16, "food"), (22, "food"), (80, "cup")])
    gt = {"eating": [[9.0, 25.0]], "drinking": [[79.0, 82.0]]}
    rep, s = run(tr, gt)
    assert s["eat_caught"] == 1 and s["eat_fa"] == 0
    assert s["drink_caught_current"] == 1 and s["drink_caught"] == 1  # drinking kept
    assert s["drink_during_eating_s_current"] > 0  # the old model fires on food ...
    assert s["drink_fa_current"] >= 1  # ... which is a drinking false alarm
    assert s["drink_during_eating_s"] == 0  # ... resolve removes it, first bite included
    assert not (rep["drink"] & rep["eat_shown"]).any()  # never both at once
    assert s["eat_during_drinking_s"] == 0


def test_shared_drinking_ignores_food_and_passes_the_gate():
    tr = trace([(10, "food"), (16, "food"), (22, "food"), (80, "cup")])
    gt = {"eating": [[9.0, 25.0]], "drinking": [[79.0, 82.0]]}
    rep = E.replay(tr, EatingParams(), 0.5, ChewingConfig(), p_cup=0.5, use_shared=True)
    s = E.score(rep, gt, tr["duration"])
    assert s["drink_caught_shared"] == 1 and s["drink_fa_shared"] == 0
    assert s["drink_during_eating_s_shared"] == 0  # no overlap even before resolve
    tot = E.total({"v": s})
    assert E.drinking_gate(tot, tot)
    worse = dict(tot, drink_recall_shared=0.0)
    assert not E.drinking_gate(tot, worse)


def test_eating_outside_labels_is_a_false_alarm():
    tr = trace([(50, "food"), (56, "food")])
    rep, s = run(tr, {"eating": [], "drinking": []})
    assert s["eat_fa"] == 1 and s["non_eat_h"] > 0


def test_merge_and_total():
    assert E.merge([(0, 2), (4, 6), (20, 21)], gap=3.0) == [[0, 6], [20, 21]]
    t = E.total({"a": {"eat_events": 2, "eat_caught": 1, "eat_fa": 1, "non_eat_h": 0.5},
                 "b": {"eat_events": 2, "eat_caught": 2, "eat_fa": 0, "non_eat_h": 0.5}})
    assert t["eat_recall"] == 0.75 and t["eat_fa_per_h"] == 1.0
