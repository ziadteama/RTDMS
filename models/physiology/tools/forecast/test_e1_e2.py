"""Focused regression tests for the W3 experiment entry points."""

import json

import numpy as np
import pandas as pd

from e1_forecast import HR_COLUMNS, _rows as e1_rows, main as e1_main
from e2_detrend import FoldLocalDetrendedLogReg, main as e2_main


def _archive(path, subjects=4, seconds=7200):
    rng = np.random.default_rng(12)
    arrays = {"subjects": np.arange(1, subjects + 1)}
    for sid in range(1, subjects + 1):
        hr = np.rint(70 + rng.normal(0, 1, seconds)).astype(np.int16)
        hr[6000:] += 8
        labels = np.zeros(seconds, dtype=np.int8)
        labels[6600:] = 2
        prefix = f"s{sid:02d}_"
        arrays.update({
            prefix + "hr": hr, prefix + "hr_clean": hr.astype(float),
            prefix + "labels": labels,
            prefix + "rr_t": np.array([1.0]), prefix + "rr_ms": np.array([857], dtype=np.int16),
            prefix + "rr_keep": np.array([True]),
        })
    np.savez_compressed(path, **arrays)


def test_detrender_fits_curve_on_training_only():
    train = pd.DataFrame({"hr_delta_bpm": [0., 1., 4., 9., 16.],
                          "time_hours": [0., 1., 2., 3., 4.]})
    held_out = pd.DataFrame({"hr_delta_bpm": [500., 600.], "time_hours": [20., 21.]})
    model = FoldLocalDetrendedLogReg().fit(train, np.array([0, 0, 1, 1, 1]))
    coefficients = model.poly_coefficients_.copy()
    model.predict_proba(held_out)
    np.testing.assert_array_equal(model.poly_coefficients_, coefficients)
    model.predict_proba(held_out.assign(hr_delta_bpm=held_out.hr_delta_bpm + 1000))
    np.testing.assert_array_equal(model.poly_coefficients_, coefficients)


def test_e1_nan_filter_is_shared_by_all_feature_sets(tmp_path):
    path = tmp_path / "streams.npz"
    _archive(path, subjects=4, seconds=1200)
    frame, dropped = e1_rows(path, 5, False, None)
    assert dropped > 0
    assert frame[HR_COLUMNS].notna().all().all()
    assert len(frame) == len(frame[["time_hours"]])


def test_experiment_mains_write_documented_summaries(tmp_path, monkeypatch):
    archive = tmp_path / "streams.npz"
    _archive(archive)
    out = tmp_path / "results"
    def fake_run(frame, make_model, columns, baseline, horizon, seed=0):
        subjects = sorted(frame.subject.unique())
        scores = {int(sid): 0.5 for sid in subjects}
        result = {"mean_auroc": 0.5, "per_subject_auroc": scores,
                  "n_rows": len(frame), "shuffled_control": {"mean_auroc": 0.5}}
        if baseline is not None:
            result["bootstrap"] = {"n_subjects": len(subjects), "ci_diff": [0., 0.]}
        return result
    monkeypatch.setattr("e1_forecast.run_arm", fake_run)
    monkeypatch.setattr("e2_detrend.run_arm", fake_run)
    monkeypatch.setattr("e1_forecast.paired_bootstrap", lambda model, baseline: {"ci_diff": [0., 0.]})
    e1_main(["--npz", str(archive), "--tag", "synthetic", "--horizons", "5",
             "--out-dir", str(out)])
    e2_main(["--npz", str(archive), "--tag", "synthetic", "--horizons", "5",
             "--out-dir", str(out)])
    e1 = json.loads((out / "e1_synthetic_h5.json").read_text())
    e2 = json.loads((out / "e2_synthetic_h5.json").read_text())
    assert set(e1) >= {"experiment", "tag", "horizon_min", "arms", "extra_bootstrap_vs_logreg_time"}
    assert set(e1["arms"]) == {"logreg_time", "logreg_hr", "logreg_hr_time",
                                "hgb_time", "hgb_hr", "hgb_hr_time"}
    assert set(e2) >= {"experiment", "tag", "horizon_min", "arms"}
    assert set(e2["arms"]) == {"logreg_time", "logreg_resid", "logreg_resid_time", "logreg_hr"}
