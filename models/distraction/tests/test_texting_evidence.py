"""Synthetic checks for k-of-n texting votes, resets, timing, and val search."""

import inspect
import json
import sys
from math import ceil
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_evidence import (  # noqa: E402
    DWELL,
    FRACS,
    HS,
    NS,
    apply,
    ks,
    run,
    search,
    vote,
)
from texting_wide_eval import evaluate, summarize_video  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def clip(events, scores, valid=None, driver="d1"):
    scores = np.asarray(scores, float)
    mask = np.ones(len(scores), bool) if valid is None else np.asarray(valid, bool)
    video = dict(events=events, driver=driver, file="synthetic.mp4")
    return video, clock(len(scores)), scores, mask


def test_grid_k_rounded_up():
    assert NS == (5, 10, 15, 20)
    assert FRACS == (0.3, 0.5, 0.7)
    assert HS == (0.08, 0.15, 0.25, 0.4, 0.55, 0.7, 0.85)
    assert ks(5) == (2, 3, 4)
    assert ks(10) == (3, 5, 7)
    assert ks(15) == (5, 8, 11)
    assert ks(20) == (6, 10, 14)
    assert all(k == ceil(frac * n) for n in NS for frac, k in zip(FRACS, ks(n), strict=True))


def test_vote_fixed_denominator_and_causal():
    t, p, valid = clock(6), np.array([0.9, 0.1, 0.9, 0.9, 0.1, 0.9]), np.ones(6, bool)
    frac = vote(t, p, valid, 5, 0.5)
    assert np.allclose(frac, [0.2, 0.2, 0.4, 0.6, 0.6, 0.6])
    changed = p.copy()
    changed[-1] = 0.0
    assert np.array_equal(vote(t, changed, valid, 5, 0.5)[:-1], frac[:-1])
    assert "events" not in inspect.signature(vote).parameters
    assert vote(t, p, valid, 5, 0.5)[0] == pytest.approx(1 / 5)


def test_vote_resets_on_invalid_gap_and_nonmonotonic():
    p = np.array([0.9, 0.9, 0.9, 0.9, 0.9])
    held = vote(clock(5), p, np.ones(5, bool), 5, 0.5)
    assert held[-1] == pytest.approx(1.0)
    broken = vote(clock(5), p, np.array([True, True, False, True, True]), 5, 0.5)
    assert broken[2] == 0.0
    assert broken[3] == pytest.approx(0.2)
    assert broken[4] == pytest.approx(0.4)
    gapped = vote(np.array([0.0, 0.2, 0.46, 0.66, 0.86]), p, np.ones(5, bool), 5, 0.5)
    assert gapped[2] == pytest.approx(0.2)
    even = vote(np.array([0.0, 0.25, 0.5, 0.75, 1.0]), p, np.ones(5, bool), 5, 0.5)
    assert even[-1] == pytest.approx(1.0)
    back = vote(np.array([0.0, 0.2, 0.1, 0.3, 0.5]), p, np.ones(5, bool), 5, 0.5)
    assert back[2] == pytest.approx(0.2)


def test_timing_k_of_n_with_zero_dwell():
    data = clip([[0.0, 2.0, 5]], [0.9] * 10)
    voted = apply([data], 5, 0.5)[0]
    high = 2 / 5
    rows = summarize_video(*voted, high, DWELL)
    assert rows[0]["delay"] == pytest.approx(0.2)
    report = evaluate("val", [voted], high, DWELL)
    assert report["stats"]["hits"] == 1 and report["stats"]["positives"] == 1
    assert report["strict_stats"]["hits"] == 1
    late = apply([clip([[0.0, 2.0, 5]], [0.1] * 6 + [0.9] * 4)], 5, 0.5)[0]
    late_rows = summarize_video(*late, high, DWELL)
    assert late_rows[0]["delay"] == pytest.approx(1.4)


def test_search_keeps_evaluate_stats(tmp_path, monkeypatch):
    import texting_evidence as evidence

    data = [
        clip([[0.0, 2.0, 5]], [0.9] * 10),
        clip([[0.0, 2.0, 0]], [0.1] * 10, driver="d2"),
    ]
    rows = search(data)
    assert len(rows) == len(NS) * 3 * len(HS)
    sample = next(r for r in rows if r["n"] == 5 and r["k"] == 2 and r["h"] == 0.55)
    exact = evaluate("val", apply(data, 5, 0.55), 2 / 5, DWELL)
    assert sample["stats"] == exact["stats"]
    assert sample["strict_stats"] == exact["strict_stats"]
    assert sample["threshold"] == pytest.approx(0.4) and sample["dwell"] == 0.0
    folder = tmp_path / "large"
    folder.mkdir()
    monkeypatch.setattr(evidence, "load", lambda split, name, root=None: data)
    saved = run(tmp_path)
    written = json.loads((folder / "evidence.json").read_text(encoding="utf-8"))
    assert written == json.loads(json.dumps(saved))
    assert written[0]["n"] in NS and "k" in written[0] and "h" in written[0]
    with pytest.raises(ValueError, match="shape"):
        vote(clock(2), [0.9], [True, True], 5, 0.5)
