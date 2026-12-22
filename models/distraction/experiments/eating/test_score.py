"""Tests for the eating-onset scoring rule; test names carry the rule number."""

import pytest

from score import by_driver, score


def video(name="v", driver="d", duration=3600.0, eat=(), ignore=(), other=(), onsets=()):
    return {
        "name": name, "driver": driver, "duration": duration, "eat": list(eat),
        "ignore": list(ignore), "other": list(other), "onsets": list(onsets),
    }


def one(**kw):
    return score([video(**kw)])


def test_r1_spans_closer_than_10s_merge():
    r = one(eat=[(119.9, 130), (100, 110)], onsets=[105, 125])
    assert (r["events"], r["caught"], r["false_alarms"]) == (1, 1, 0)


def test_r1_gap_of_10s_stays_two_events():
    assert one(eat=[(100, 110), (120, 130)])["events"] == 2


def test_r1_nested_span_keeps_outer_end():
    r = one(eat=[(100, 200), (110, 120), (205, 210)], onsets=[199])
    assert (r["events"], r["caught"]) == (1, 1)


@pytest.mark.parametrize("t,caught", [(99, 1), (113, 1), (98.9, 0), (113.1, 0)])
def test_r2_window_edges(t, caught):
    r = one(eat=[(100, 110)], onsets=[t])
    assert (r["caught"], r["false_alarms"]) == (caught, 1 - caught)


def test_r2_several_onsets_count_once():
    r = one(eat=[(100, 110)], onsets=[101, 102, 103])
    assert (r["caught"], r["false_alarms"]) == (1, 0)


def test_r3_delay_is_first_onset_minus_start_and_median():
    r = one(eat=[(100, 110), (200, 210), (300, 310)], onsets=[108, 99.5, 202, 306])
    assert r["delay_median"] == pytest.approx(2.0)
    assert one(eat=[(100, 110)], onsets=[99.5])["delay_median"] == pytest.approx(-0.5)
    assert one(eat=[(100, 110)])["delay_median"] is None


def test_r4_ignored_onset_is_dropped_but_event_window_wins():
    r = one(eat=[(100, 110)], ignore=[(50, 60), (105, 120)], onsets=[50, 60, 106, 118])
    assert (r["caught"], r["false_alarms"]) == (1, 0)


def test_r5_every_other_onset_is_a_false_alarm():
    assert one(onsets=[10, 10, 10.1])["false_alarms"] == 3


def test_r6_hours_exclude_union_clipped_to_duration():
    # windows [0,13] (clipped from -1) and [3589,3600] (clipped), ignore overlaps the first
    r = one(eat=[(0, 10), (3590, 3599)], ignore=[(5, 20), (15, 30), (4000, 5000)])
    assert r["fa_hours"] == pytest.approx((3600 - 30 - 11) / 3600)


def test_r6_hours_sum_over_videos():
    assert score([video(), video(duration=1800)])["fa_hours"] == pytest.approx(1.5)


def test_r7_first_containing_label_else_unlabelled():
    other = [(0, 20, "drink"), (10, 30, "phone")]
    r = one(other=other, onsets=[15, 20, 25, 99])
    assert r["fa_by_label"] == {"drink": 2, "phone": 1, "unlabelled": 1}


def test_r8_wilson_13_of_19():
    eat = [(100 * i, 100 * i + 5) for i in range(1, 20)]
    r = one(eat=eat, onsets=[100 * i for i in range(1, 14)])
    assert r["recall"] == pytest.approx(13 / 19)
    assert (r["recall_lo"], r["recall_hi"]) == pytest.approx((0.460, 0.846), abs=1e-3)


@pytest.mark.parametrize("k,lo,hi", [
    (0, 0.0, 3.689), (10, 4.795, 18.390), (300, 267.01, 335.91), (900, 842.1, 960.8),
])
def test_r8_exact_poisson(k, lo, hi):
    r = one(onsets=[1.0] * k)  # exactly one hour, so the rate equals the count
    assert r["fa_per_h"] == pytest.approx(k)
    assert r["fa_lo"] == pytest.approx(lo, rel=2e-3, abs=1e-3)
    assert r["fa_hi"] == pytest.approx(hi, rel=2e-3, abs=1e-3)


def test_r9_precision_and_f1():
    r = one(eat=[(100, 110), (200, 210)], onsets=[100, 500, 600, 700])
    assert r["precision"] == pytest.approx(0.25)
    assert r["f1"] == pytest.approx(2 * 0.25 * 0.5 / 0.75)


def test_r9_undefined_and_zero():
    silent = one(eat=[(100, 110)])
    assert (silent["precision"], silent["f1"], silent["recall"]) == (None, None, 0.0)
    no_events = one(onsets=[5])
    assert (no_events["recall"], no_events["recall_lo"], no_events["f1"]) == (None, None, None)
    assert no_events["precision"] == 0.0
    assert one(eat=[(100, 110)], onsets=[500])["f1"] == 0.0


def test_r10_keys_and_missed():
    r = one(name="clip", eat=[(100, 110), (115, 120), (300, 310)], onsets=[300])
    assert set(r) == {
        "events", "caught", "recall", "recall_lo", "recall_hi", "false_alarms", "fa_hours",
        "fa_per_h", "fa_lo", "fa_hi", "precision", "f1", "delay_median", "fa_by_label", "missed",
    }
    assert r["missed"] == [("clip", 100, 120)]


def test_by_driver_groups_videos():
    r = by_driver([
        video(driver="a", eat=[(100, 110)], onsets=[100]),
        video(driver="b", onsets=[5]),
        video(driver="a", onsets=[5]),
    ])
    assert set(r) == {"a", "b"}
    assert (r["a"]["caught"], r["a"]["false_alarms"], r["b"]["false_alarms"]) == (1, 1, 1)


def test_empty_and_zero_hours_give_none():
    for r in (score([]), one(duration=0.0, onsets=[1])):
        assert (r["fa_per_h"], r["fa_lo"], r["fa_hi"], r["recall"]) == (None, None, None, None)
    assert by_driver([]) == {}
