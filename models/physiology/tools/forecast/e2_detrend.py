"""E2: evaluate fold-local population detrending of Garmin-like heart rate."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler
from sklearn.base import BaseEstimator, ClassifierMixin

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE.parent)]

from features import build_rows, load_streams  # noqa: E402
from harness import forecast_labels, run_arm, write_result  # noqa: E402

HR_COLUMNS = ["hr_delta_bpm"]


class FoldLocalDetrendedLogReg(BaseEstimator, ClassifierMixin):
    """Logistic regression on a training-fold-fitted cubic HR/time residual."""

    def __init__(self, include_time: bool = False):
        self.include_time = include_time

    def fit(self, X, y):
        values = X[["hr_delta_bpm", "time_hours"]].to_numpy(dtype=float)
        self.poly_coefficients_ = np.polyfit(values[:, 1], values[:, 0], 3)
        residual = values[:, 0] - np.polyval(self.poly_coefficients_, values[:, 1])
        features = residual[:, None]
        if self.include_time:
            features = np.column_stack((features, values[:, 1]))
        self.model_ = make_pipeline(
            StandardScaler(),
            LogisticRegression(class_weight="balanced", max_iter=1000, random_state=0),
        )
        self.model_.fit(features, y)
        return self

    def predict_proba(self, X):
        values = X[["hr_delta_bpm", "time_hours"]].to_numpy(dtype=float)
        residual = values[:, 0] - np.polyval(self.poly_coefficients_, values[:, 1])
        features = residual[:, None]
        if self.include_time:
            features = np.column_stack((features, values[:, 1]))
        return self.model_.predict_proba(features)


def _logreg():
    return make_pipeline(StandardScaler(), LogisticRegression(
        class_weight="balanced", max_iter=1000, random_state=0))


def _parse_horizons(value: str) -> list[int]:
    horizons = [int(item) for item in value.split(",") if item.strip()]
    if not horizons or any(h <= 0 for h in horizons):
        raise ValueError("horizons must be a comma-separated list of positive minutes")
    return horizons


def _rows(npz: Path, horizon: int, clean: bool, max_subjects: int | None):
    streams = load_streams(npz)
    if max_subjects is not None:
        streams = dict(list(streams.items())[:max_subjects])
    frame = forecast_labels(build_rows(streams, step_s=10, clean=clean), horizon)
    before = len(frame)
    frame = frame.dropna(subset=HR_COLUMNS).reset_index(drop=True)
    return frame, before - len(frame)


def _evaluate(frame: pd.DataFrame, horizon: int, tag: str, clean: bool, dropped: int,
              out_dir: Path) -> None:
    time = run_arm(frame, _logreg, ["time_hours"], None, horizon, seed=0)
    baseline = time["per_subject_auroc"]
    arms = {"logreg_time": time}
    specs = {
        "logreg_resid": (lambda: FoldLocalDetrendedLogReg(False), ["hr_delta_bpm", "time_hours"]),
        "logreg_resid_time": (lambda: FoldLocalDetrendedLogReg(True), ["hr_delta_bpm", "time_hours"]),
        "logreg_hr": (_logreg, ["hr_delta_bpm"]),
    }
    for name, (factory, columns) in specs.items():
        arms[name] = run_arm(frame, factory, columns, baseline, horizon, seed=0)
    payload = {
        "experiment": "e2", "tag": tag, "horizon_min": horizon,
        "clean_upper_bound": clean, "n_rows_dropped_nan": dropped, "arms": arms,
    }
    name = f"e2_{tag}_{'clean_' if clean else ''}h{horizon}.json"
    write_result(out_dir / name, payload)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--npz", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--horizons", default="5,10,15")
    parser.add_argument("--out-dir", type=Path, default=Path(__file__).resolve().parents[2] / "results" / "forecast")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--max-subjects", type=int)
    args = parser.parse_args(argv)
    for horizon in _parse_horizons(args.horizons):
        frame, dropped = _rows(args.npz, horizon, args.clean, args.max_subjects)
        _evaluate(frame, horizon, args.tag, args.clean, dropped, args.out_dir)


if __name__ == "__main__":
    main()
