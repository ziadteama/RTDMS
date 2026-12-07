"""Synthetic checks for the production Garmin HRV replay and E1 HRV CLI."""

from __future__ import annotations

import json

import numpy as np

from e1_hrv import main
from hrv_features import HRV_COLUMNS, hrv_rows


def _streams(subjects=6, seconds=900, keep=None):
    arrays = {}
    for sid in range(1, subjects + 1):
        labels = np.zeros(seconds, dtype=np.int8)
        labels[780:] = 2
        rr_t = np.arange(1.0, seconds + 1.0, 60 / 70)
        rr_t = rr_t[rr_t <= seconds]
        rr_ms = np.full(len(rr_t), round(60000 / 70), dtype=np.int16)
        rr_keep = np.ones(len(rr_t), dtype=bool) if keep is None else keep(rr_t)
        hr = np.full(seconds, 70, dtype=np.int16)
        arrays[sid] = {"hr": hr, "hr_clean": hr.astype(float), "labels": labels,
                       "rr_t": rr_t, "rr_ms": rr_ms, "rr_keep": rr_keep}
    return arrays


def _archive(path, streams):
    data = {"subjects": np.asarray(sorted(streams))}
    for sid, values in streams.items():
        data.update({f"s{sid:02d}_{key}": value for key, value in values.items()})
    np.savez(path, **data)


def test_coverage_gate_and_clean_upper_bound():
    full = hrv_rows(_streams(subjects=1), step_s=10)
    dropped = hrv_rows(_streams(subjects=1, keep=lambda t: (np.floor(t) % 2) == 0), step_s=10)
    clean = hrv_rows(_streams(subjects=1, keep=lambda t: (np.floor(t) % 2) == 0), step_s=10,
                     clean=True)
    assert full.rmssd_ms.notna().sum() > 0
    assert dropped.rmssd_ms.notna().sum() < len(dropped) / 2
    assert clean.rmssd_ms.notna().sum() > dropped.rmssd_ms.notna().sum()


def test_future_beats_do_not_change_past_rows():
    original = _streams(subjects=1, seconds=900)
    altered = _streams(subjects=1, seconds=900)
    altered[1]["rr_ms"][altered[1]["rr_t"] > 650] = 1200
    first = hrv_rows(original, step_s=10)
    second = hrv_rows(altered, step_s=10)
    past = first.t_s <= 650
    np.testing.assert_allclose(first.loc[past, HRV_COLUMNS].to_numpy(),
                               second.loc[past, HRV_COLUMNS].to_numpy(), equal_nan=True)


def test_packet_boundary_hides_beat_from_prior_second():
    original = _streams(subjects=1, seconds=700)[1]
    altered = {key: value.copy() for key, value in original.items()}
    altered["rr_t"] = np.r_[altered["rr_t"], 400.5]
    altered["rr_ms"] = np.r_[altered["rr_ms"], 1200]
    altered["rr_keep"] = np.r_[altered["rr_keep"], True]
    first = hrv_rows({1: original}, step_s=1)
    second = hrv_rows({1: altered}, step_s=1)
    past = first.t_s <= 400
    np.testing.assert_allclose(first.loc[past, HRV_COLUMNS].to_numpy(),
                               second.loc[past, HRV_COLUMNS].to_numpy(), equal_nan=True)


def test_trend_needs_six_accepted_values():
    rows = hrv_rows(_streams(subjects=1, seconds=650), step_s=10)
    assert rows.loc[rows.t_s < 360, "rmssd_trend_10m"].isna().all()


def test_tiny_main_with_all_hrv_missing(tmp_path):
    streams = _streams(subjects=6, seconds=720, keep=lambda t: np.zeros(len(t), dtype=bool))
    path = tmp_path / "streams.npz"
    _archive(path, streams)
    main(["--npz", str(path), "--tag", "test", "--horizons", "5", "--out-dir", str(tmp_path)])
    result = json.loads((tmp_path / "e1hrv_test_h5.json").read_text())
    assert {"usable_hrv_rows", "n_rows_hr_complete", "subjects_with_usable_hrv", "row_sets"} <= set(result)
    assert all("skipped" in arm for arms in result["row_sets"].values() for arm in arms["arms"].values())
