import numpy as np
from texting_timing_check import halves, onsets, rank, split


def seq(bits, step=0.2):
    return np.array(bits, dtype=bool), np.arange(len(bits)) * step


def test_onset_within_cooldown_merged():
    on, t = seq([1, 1, 0, 0, 1, 1])  # off 0.4-0.6 s, restart at 0.8 s
    assert onsets(on, t, 0).sum() == 2
    assert onsets(on, t, 3).sum() == 1


def test_onset_after_cooldown_counted():
    on, t = seq([1, 0] + [0] * 20 + [1])  # last on 0.0 s, restart at 4.4 s
    assert onsets(on, t, 3).sum() == 2
    assert onsets(on, t, 5).sum() == 1


def test_zero_cooldown_equals_plain_rising_edges():
    rng = np.random.default_rng(0)
    on, t = seq(rng.random(200) < 0.4)
    plain = on & ~np.concatenate([[False], on[:-1]])
    assert (onsets(on, t, 0) == plain).all()


def test_merged_episode_chains():
    on, t = seq([1, 0, 0, 1, 0, 0, 1])  # gaps of 0.4 s each
    assert onsets(on, t, 1).sum() == 1


def test_halves_deterministic_disjoint():
    ids = ["d5", "d1", "d3", "d2", "d1", "d4"]
    a, b = halves(ids)
    assert (a, b) == (halves(ids[::-1])[0], halves(ids[::-1])[1])
    assert a == ["d1", "d3", "d5"] and b == ["d2", "d4"]
    assert not set(a) & set(b)


def row(driver, positive, alerts, delay=None):
    return dict(driver=driver, positive=positive, alerts=alerts, delay=delay, ticks=10,
                duration=3600.0, available=10, label=2 if positive else 0, length=5.0)


def test_split_chooses_on_half_and_tests_on_other():
    g = {}
    for name, hit_driver in (("control|C0", "a"), ("x|C0", "b")):
        meta = dict(variant="control" if name.startswith("control") else "reset", W=1, C=0)
        rows = [row("a", True, int(hit_driver == "a"), 1.0 if hit_driver == "a" else None),
                row("b", True, int(hit_driver == "b"), 1.0 if hit_driver == "b" else None),
                row("a", False, 0), row("b", False, 0)]
        g[name] = (meta, rows)
    out = split(g, ["a", "b"])
    assert out["directions"]["A->B"]["chosen"] == "x|C0"
    assert out["directions"]["B->A"]["chosen"] == "x|C0"
    assert out["directions"]["B->A"]["test"]["hits"] == 0
    assert split(g, ["a", "b"]) == out
    assert rank({}) == []

