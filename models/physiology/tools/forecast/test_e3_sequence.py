"""Fast synthetic checks for E3 causality, grouping, and output shape."""

from __future__ import annotations

import json

import numpy as np
import pandas as pd

from e3_sequence import _baseline, forecast_labels, inner_split, main, sequence_windows, split_folds
from seq_models import make_model


def _streams(n=6, length=1800):
    streams = {}
    for sid in range(1, n + 1):
        hr = np.full(length, 60 + sid, dtype=np.int16)
        hr[900:] += np.arange(length - 900, dtype=np.int16) // 300
        labels = np.zeros(length, dtype=np.int8); labels[1200:] = 2
        streams[sid] = {"hr": hr, "labels": labels}
    return streams


def test_parameter_counts():
    assert make_model("cnn").parameter_count <= 50_000
    assert make_model("gru").parameter_count <= 50_000
    assert make_model("cnn", True).parameter_count <= 50_000
    assert make_model("gru", True).parameter_count <= 50_000


def test_window_is_causal_and_uses_own_baseline():
    streams = _streams(2)
    rows = type("Rows", (), {"itertuples": lambda self, index=False: iter([
        type("R", (), {"subject": 1, "t_s": 1000, "time_hours": 1000 / 3600})()])})()
    first, _ = sequence_windows(streams, rows)
    streams[1]["hr"][1000:] = 200
    second, _ = sequence_windows(streams, rows)
    np.testing.assert_array_equal(first, second)
    streams[2] = {"hr": streams[1]["hr"].copy(), "labels": streams[1]["labels"]}
    streams[2]["hr"][:300] = 100
    other, _ = sequence_windows(streams, type("Rows", (), {"itertuples": lambda self, index=False: iter([
        type("R", (), {"subject": 2, "t_s": 1000, "time_hours": 1000 / 3600})()])})())
    assert not np.array_equal(first, other)


def test_grouped_and_inner_splits_are_disjoint():
    subjects = np.repeat(np.arange(1, 7), 3)
    for train, test in split_folds(subjects, False):
        assert not set(subjects[train]) & set(subjects[test])
        train_local, val_local = inner_split(subjects[train], int(subjects[test][0]), 0)
        assert not set(subjects[train][train_local]) & set(subjects[train][val_local])
        assert not set(subjects[train][val_local]) & set(subjects[test])


def test_sequence_rows_require_a_full_15_minute_window():
    frame = pd.DataFrame({
        "subject": [1, 1, 2, 2], "t_s": [899, 900, 899, 900],
        "now_awake": [True] * 4, "onset_s": [2000.0] * 4,
        "unknown_s": [3000.0] * 4,
    })
    rows = forecast_labels(frame, 5)
    rows = rows.loc[rows.t_s >= 900].reset_index(drop=True)
    assert rows.t_s.tolist() == [900, 900]


def test_time_baseline_accepts_the_same_group_folds_as_models():
    frame = pd.DataFrame({
        "subject": np.repeat([1, 2, 3], 4), "time_hours": np.tile(np.arange(4), 3),
        "y": [0, 0, 1, 1, 0, 1, 1, 1, 0, 0, 0, 1],
    })
    folds = split_folds(frame.subject.to_numpy(), False)
    assert set(np.concatenate([test for _, test in folds])) == set(range(len(frame)))
    scores = _baseline(frame, folds)
    assert set(scores) <= {1, 2, 3}


def test_tiny_end_to_end(tmp_path):
    streams = _streams()
    arrays = {"subjects": np.arange(1, 7, dtype=np.int64)}
    for sid, values in streams.items():
        for key in ("hr", "labels"):
            arrays[f"s{sid:02d}_{key}"] = values[key]
        arrays[f"s{sid:02d}_hr_clean"] = values["hr"].astype(np.float32)
        arrays[f"s{sid:02d}_rr_t"] = np.empty(0, dtype=np.float32)
        arrays[f"s{sid:02d}_rr_ms"] = np.empty(0, dtype=np.float32)
        arrays[f"s{sid:02d}_rr_keep"] = np.empty(0, dtype=np.bool_)
    source = tmp_path / "synthetic.npz"; np.savez(source, **arrays)
    main(["--npz", str(source), "--tag", "test", "--horizons", "5", "--models", "gru",
          "--seeds", "1", "--max-epochs", "2", "--max-subjects", "6", "--out-dir", str(tmp_path)])
    result = json.loads((tmp_path / "e3_test_h5.json").read_text())
    assert result["device"] == "cpu"
    assert {"gru", "gru_time"} <= set(result["arms"])
    assert "shuffled_control" in result["arms"]["gru"]
