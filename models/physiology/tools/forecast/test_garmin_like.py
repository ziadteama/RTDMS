"""Synthetic tests for the Garmin-like stream transforms."""

import numpy as np

from garmin_like import bursty_keep_mask, rr_stream, smoothed_hr_1hz


def test_constant_hr_and_dtypes() -> None:
    hr, clean = smoothed_hr_1hz(np.arange(21, dtype=float), n_beats=5, n_sec=20)
    assert hr.dtype == np.int16
    assert clean.dtype == np.float32
    np.testing.assert_array_equal(hr[:4], 0)
    np.testing.assert_array_equal(hr[4:], 60)
    assert np.isnan(clean[:4]).all()
    np.testing.assert_array_equal(clean[4:], 60)


def test_gaps_and_invalid_rr() -> None:
    peaks = np.array([0, 1, 2, 3, 4, 5, 14, 15], dtype=float)
    hr, clean = smoothed_hr_1hz(peaks, n_beats=5, n_sec=15)
    assert hr[9] == 60  # sample at t=10, exactly five seconds after the last beat
    np.testing.assert_array_equal(hr[10:13], 0)
    assert np.isnan(clean[10:13]).all()
    np.testing.assert_array_equal(hr[13:], 60)  # nine-second RR is excluded


def test_rounded_hr_preserves_unrounded_clean_hr() -> None:
    hr, clean = smoothed_hr_1hz(np.array([0, 0.9, 1.8]), n_beats=2, n_sec=2)
    assert hr[1] == 67
    np.testing.assert_allclose(clean[1], 60000 / 900)


def test_bursty_mask() -> None:
    keep = bursty_keep_mask(20000, seed=42)
    assert keep.dtype == np.bool_
    np.testing.assert_array_equal(keep, bursty_keep_mask(20000, seed=42))
    assert 0.4 <= (~keep).mean() <= 0.6
    edges = np.flatnonzero(np.diff(np.r_[False, ~keep, False]))
    assert 3 <= (edges[1::2] - edges[::2]).mean() <= 12


def test_rr_stream_uses_batch_keep_flag() -> None:
    peaks = np.array([0.25, 0.75, 1, 1.75, 2.25, 3])
    keep = np.array([True, False, True])
    times, rr, kept = rr_stream(peaks, keep)
    assert times.dtype == np.float64
    assert rr.dtype == np.int16
    assert kept.dtype == np.bool_
    np.testing.assert_array_equal(times, peaks[1:])
    np.testing.assert_array_equal(rr, [500, 250, 750, 500, 750])
    np.testing.assert_array_equal(kept, [True, False, False, True, False])


def test_hr_sampling_is_causal() -> None:
    s = 10
    peaks = np.arange(21, dtype=float)
    changed = np.r_[peaks[peaks <= s], np.arange(s + 0.5, 21, 0.5)]
    hr, _ = smoothed_hr_1hz(peaks, n_beats=3, n_sec=20)
    changed_hr, _ = smoothed_hr_1hz(changed, n_beats=3, n_sec=20)
    np.testing.assert_array_equal(hr[:s], changed_hr[:s])
    assert hr[s] != changed_hr[s]
