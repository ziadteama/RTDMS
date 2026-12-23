import pytest
from texting_timing import Window


def run(win, seq):
    return [win.step(i * 0.2, ok, p)[0] for i, (ok, p) in enumerate(seq)]


def test_onset_and_hysteresis():
    w = Window(1, 0.6, 0.25, "reset")
    out = run(w, [(True, 0.9)] * 5 + [(True, 0.0)] * 5)
    assert out[:2] == [False] * 2 and out[2]  # needs 3 valid ticks
    assert out[7]  # 2/5 hits: above f/2=0.3
    assert not out[8]  # 1/5 releases


def test_min_valid_ticks():
    w = Window(2, 0.6, 0.25, "reset")  # needs 5 valid ticks
    assert not any(run(w, [(True, 0.9)] * 4))
    assert w.step(0.8, True, 0.9)[0]


def test_reset_vs_hold():
    seq = [(True, 0.9)] * 5 + [(False, 0.0)] + [(True, 0.9)]
    reset = run(Window(1, 0.6, 0.25, "reset"), seq)
    hold = run(Window(1, 0.6, 0.25, "hold"), seq)
    assert reset[4] and hold[4]
    assert not reset[6]  # one tick after reset, below min valid
    assert hold[6]  # memory survived the gap


def test_invalid_tick_flag_false_and_none():
    for mode in ("reset", "hold"):
        w = Window(1, 0.6, 0.25, mode)
        run(w, [(True, 0.9)] * 5)
        assert w.step(1.0, False) == (False, None)


def test_hold_clears_after_long_gap():
    w = Window(5, 0.6, 0.25, "hold")
    run(w, [(True, 0.9)] * 15)
    for k in range(7):
        w.step(3.0 + 0.2 * k, False)
    assert not w.ticks and not w.on


def test_nonmonotonic_raises():
    w = Window(1, 0.6, 0.25, "hold")
    w.step(1.0, True, 0.5)
    with pytest.raises(ValueError):
        w.step(1.0, True, 0.5)
