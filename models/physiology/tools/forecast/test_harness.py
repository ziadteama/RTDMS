"""Synthetic regression tests for the Garmin HR forecasting harness."""

import json

import numpy as np
import pandas as pd
import pytest
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

from features import BASELINE_S, build_rows, load_streams
from harness import (
    assert_no_leak,
    forecast_labels,
    lead_time,
    loso_predict,
    mean_auroc,
    paired_bootstrap,
    recall_at_far,
    row_thresholds,
    run_arm,
    shuffled_control,
    write_result,
)


def _model():
    return make_pipeline(StandardScaler(), LogisticRegression())


@pytest.fixture
def signal_frame():
    rng = np.random.default_rng(73)
    subject = np.repeat(np.arange(1, 13), 100)
    y = rng.integers(0, 2, size=len(subject))
    return pd.DataFrame({"subject": subject, "y": y, "hr": rng.normal(y * 2, 1)})


def test_feature_equal_to_target_is_rejected(signal_frame):
    frame = signal_frame.assign(future_feature=signal_frame.y)
    with pytest.raises(ValueError, match="identical"):
        assert_no_leak(frame, ["future_feature"])
    with pytest.raises(ValueError, match="identical"):
        loso_predict(frame, _model, ["future_feature"])


def test_rank_and_name_leaks_are_rejected(signal_frame):
    frame = signal_frame.assign(rank=signal_frame.y * 100 + signal_frame.hr)
    with pytest.raises(ValueError, match="ranks"):
        assert_no_leak(frame, ["rank"])
    for name in ("y", "onset_s", "unknown_s", "now_awake", "label_next", "y_10m"):
        with pytest.raises(ValueError, match="Label or future"):
            assert_no_leak(frame, [name])


def test_shuffled_control_is_near_chance(signal_frame):
    prob = loso_predict(signal_frame, _model, ["hr"])
    assert mean_auroc(signal_frame, prob) > 0.8
    shuffled = shuffled_control(signal_frame, _model, ["hr"], seed=31)
    assert 0.4 <= shuffled["mean_auroc"] <= 0.6
    assert shuffled == shuffled_control(signal_frame, _model, ["hr"], seed=31)


def test_scaler_fits_on_training_subjects_only(signal_frame):
    fit_subjects = []
    held_out_subjects = []

    class SpyScaler(StandardScaler):
        def fit(self, x, y=None):
            self.subjects = set(signal_frame.loc[x.index, "subject"])
            fit_subjects.append(self.subjects)
            return super().fit(x, y)

        def transform(self, x):
            subjects = set(signal_frame.loc[x.index, "subject"])
            if subjects != self.subjects:
                assert len(subjects) == 1
                assert subjects.isdisjoint(self.subjects)
                held_out_subjects.extend(subjects)
            return super().transform(x)

    prob = loso_predict(signal_frame, lambda: make_pipeline(SpyScaler(), LogisticRegression()), ["hr"])
    assert np.isfinite(prob).all()
    all_subjects = set(signal_frame.subject)
    assert held_out_subjects == sorted(all_subjects)
    assert fit_subjects == [all_subjects - {sid} for sid in held_out_subjects]


def test_forecast_labels():
    frame = pd.DataFrame(
        [
            ("already_drowsy", False, 401, 2000),
            ("five_minutes", True, 700, 2000),
            ("ten_minutes", True, 1000, 2000),
            ("fifteen_minutes", True, 1300, 2000),
            ("known_negative", True, np.nan, 2000),
            ("unknown_at_five", True, np.nan, 700),
            ("unknown_at_ten", True, 1500, 1000),
            ("positive_before_censor_check", True, 680, 650),
        ],
        columns=["case", "now_awake", "onset_s", "unknown_s"],
    ).assign(t_s=400)
    horizons = [forecast_labels(frame, h) for h in (5, 10, 15)]
    labels = [dict(zip(rows.case, rows.y, strict=True)) for rows in horizons]
    assert labels[0] == {
        "five_minutes": 1, "ten_minutes": 0, "fifteen_minutes": 0,
        "known_negative": 0, "unknown_at_ten": 0,
    }
    assert labels[1] == {
        "five_minutes": 1, "ten_minutes": 1, "fifteen_minutes": 0,
        "known_negative": 0,
    }
    assert labels[2] == {**labels[1], "fifteen_minutes": 1}
    positives = [{case for case, y in items.items() if y} for items in labels]
    assert positives[0] < positives[1] < positives[2]
    for rows in horizons:
        assert rows.index.equals(pd.RangeIndex(len(rows)))
        assert pd.api.types.is_integer_dtype(rows.y)


def test_feature_causality_and_baseline():
    hr = np.full(1500, 70, dtype=np.int16)
    labels = np.zeros(len(hr), dtype=np.int8)
    labels[701] = 8
    labels[721] = 2
    cutoff = 700
    changed = hr.copy()
    changed[cutoff:] = 80
    original = build_rows({11: {"hr": hr, "labels": labels}})
    perturbed = build_rows({11: {"hr": changed, "labels": labels}})
    before = original.loc[original.t_s <= cutoff]
    pd.testing.assert_frame_equal(before, perturbed.loc[perturbed.t_s <= cutoff])
    assert (original.t_s > BASELINE_S).all()
    assert original.t_s.min() == 310
    assert perturbed.loc[perturbed.t_s > cutoff, "hr_bpm"].ne(70).any()
    row = before.iloc[-1]
    assert row.now_awake and row.onset_s == 721 and row.unknown_s == 701
    assert not original.loc[original.t_s == 710, "now_awake"].item()


def test_load_streams_and_clean_window_features(tmp_path):
    size = 1901
    hr = 70 + np.arange(size) * 0.01
    arrays = {
        "hr": np.full(size, 70, dtype=np.int16),
        "hr_clean": hr,
        "labels": np.zeros(size, dtype=np.int8),
        "rr_t": np.array([2.0]),
        "rr_ms": np.array([750], dtype=np.int16),
        "rr_keep": np.array([True]),
    }
    path = tmp_path / "streams.npz"
    np.savez_compressed(path, subjects=[5], **{f"s05_{key}": value for key, value in arrays.items()})
    streams = load_streams(path)
    assert streams.keys() == {5}
    for key, values in arrays.items():
        np.testing.assert_array_equal(streams[5][key], values)
    result = build_rows(streams, clean=True)
    first, last = result.iloc[0], result.iloc[-1]
    assert first.hr_bpm == 73
    assert first.hr_slope_5m == pytest.approx(6)
    assert np.isnan(first.hr_slope_15m) and np.isnan(first.hr_slope_30m)
    for minutes in (5, 15, 30):
        assert last[f"hr_slope_{minutes}m"] == pytest.approx(6)
    assert last.hr_sd_5m == pytest.approx(hr[1600:1900].std())
    assert last.unknown_s == size and np.isnan(last.onset_s)


def test_paired_bootstrap():
    baseline = {1: 0.45, 2: 0.5, 3: 0.6}
    assert paired_bootstrap(baseline, baseline)["ci_diff"] == [0.0, 0.0]
    model = {3: 0.8, 1: 0.65, 2: 0.75, 9: 0.1}
    result = paired_bootstrap(model, baseline, draws=1000, seed=51)
    assert result == paired_bootstrap(model, baseline, draws=1000, seed=51)
    assert result["ci_diff"][0] > 0
    assert result["n_subjects"] == 3
    assert result["mean_diff"] == pytest.approx((0.2 + 0.25 + 0.2) / 3)


def test_recall_and_lead_time():
    frame = pd.DataFrame({
        "subject": [1] * 21 + [2] * 3,
        "t_s": [0] * 20 + [80, 50, 80, 100],
        "onset_s": [np.nan] * 20 + [120, 120, 120, 160],
        "y": [0] * 20 + [1] * 4,
    })
    prob = np.r_[np.linspace(0, 0.95, 20), 0.92, 0.91, 0.98, 0.4]
    operating_point = recall_at_far(frame, prob)
    assert operating_point["threshold"] == pytest.approx(0.9025)
    assert operating_point["recall"] == pytest.approx(2 / 3)
    assert np.isnan(operating_point["actual_far"])
    assert operating_point["threshold_rule"] == (
        "per held-out subject, from other subjects' out-of-fold negatives"
    )
    thresholds = row_thresholds(frame, prob)
    assert lead_time(frame, prob, thresholds, 5) == {
        "n_events": 2, "n_detected": 1, "median_lead_s": 70.0,
    }
    undetected = lead_time(frame, prob, 1.0, 5)
    assert undetected["n_events"] == 3 and undetected["n_detected"] == 0
    assert np.isnan(undetected["median_lead_s"])


def test_subject_threshold_does_not_use_own_labels():
    frame = pd.DataFrame({
        "subject": [1, 1, 2, 2, 3, 3],
        "y": [0, 1, 0, 1, 0, 1],
    })
    prob = np.array([0.1, 0.8, 0.2, 0.7, 0.3, 0.6])
    before = row_thresholds(frame, prob)
    flipped = frame.copy()
    flipped.loc[flipped.subject == 2, "y"] ^= 1
    after = row_thresholds(flipped, prob)
    np.testing.assert_array_equal(before[frame.subject == 2], after[frame.subject == 2])


def test_recall_and_lead_time_use_known_row_thresholds():
    frame = pd.DataFrame({
        "subject": [1, 1, 2, 2, 2], "t_s": [0, 40, 0, 50, 80],
        "onset_s": [np.nan, 100, np.nan, 100, 100], "y": [0, 1, 0, 1, 1],
    })
    prob = np.array([0.1, 0.6, 0.2, 0.7, 0.4])
    thresholds = np.full(len(frame), 0.5)
    result = recall_at_far(frame, prob)
    assert result["recall"] == pytest.approx(1.0)
    assert lead_time(frame, prob, thresholds, 5) == {
        "n_events": 2, "n_detected": 2, "median_lead_s": 55.0,
    }


def test_run_arm_records_summary_and_seeds(signal_frame):
    frame = signal_frame.assign(t_s=350, onset_s=np.where(signal_frame.y == 1, 450, np.nan))
    baseline = run_arm(frame, _model, ["hr"], None, 5)
    result = run_arm(frame, _model, ["hr"], baseline["per_subject_auroc"], 5, seed=31)
    assert result["n_rows"] == 1200 and result["n_subjects_both_classes"] == 12
    assert result["n_positive"] == frame.y.sum()
    assert result["bootstrap"]["ci_diff"] == [0.0, 0.0]
    assert result["metadata"]["seeds"] == {"bootstrap": 42, "shuffled_control": 31}


@pytest.mark.parametrize("invalid", [[0] * 201, np.array(1), np.zeros(2)])
def test_write_result_rejects_raw_data(tmp_path, invalid):
    path = tmp_path / "nested" / "result.json"
    with pytest.raises(ValueError):
        write_result(path, {"nested": [{"raw": invalid}]})
    assert not path.parent.exists()


def test_write_result_adds_metadata(tmp_path):
    path = tmp_path / "nested" / "result.json"
    write_result(path, {"metadata": {"seeds": {"model": 31}}, "undefined": np.nan})
    output = path.read_text()
    result = json.loads(output)
    assert output == json.dumps(result, sort_keys=True, indent=2) + "\n"
    assert result["metadata"]["seeds"] == {"model": 31}
    assert all(result["metadata"][key] for key in ("numpy", "pandas", "sklearn", "python"))
    assert result["undefined"] is None
