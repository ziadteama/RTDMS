"""E1: forecast drowsiness from Garmin-like heart rate streams."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd
from sklearn.ensemble import HistGradientBoostingClassifier
from sklearn.linear_model import LogisticRegression
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE.parent)]

from features import build_rows, load_streams  # noqa: E402
from harness import forecast_labels, paired_bootstrap, run_arm, write_result  # noqa: E402

HR_COLUMNS = [
    "hr_delta_bpm", "hr_trend_bpm_per_10min", "hr_slope_5m", "hr_slope_15m",
    "hr_slope_30m", "hr_sd_5m",
]
TIME_COLUMNS = ["time_hours"]


def _logreg():
    return make_pipeline(
        StandardScaler(),
        LogisticRegression(class_weight="balanced", max_iter=1000, random_state=0),
    )


def _hgb():
    return HistGradientBoostingClassifier(
        max_iter=200, max_depth=3, learning_rate=0.05, class_weight="balanced",
        random_state=0,
    )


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
    arms = {}
    model_specs = (("logreg", _logreg), ("hgb", _hgb))
    feature_specs = (("time", TIME_COLUMNS), ("hr", HR_COLUMNS),
                     ("hr_time", HR_COLUMNS + TIME_COLUMNS))
    baselines = {}
    for family, make_model in model_specs:
        key = f"{family}_time"
        arms[key] = run_arm(frame, make_model, TIME_COLUMNS, None, horizon, seed=0)
        baselines[family] = arms[key]["per_subject_auroc"]
        for suffix, columns in feature_specs[1:]:
            key = f"{family}_{suffix}"
            arms[key] = run_arm(frame, make_model, columns, baselines[family], horizon, seed=0)
    extra = {
        f"hgb_{suffix}": paired_bootstrap(arms[f"hgb_{suffix}"]["per_subject_auroc"],
                                           baselines["logreg"])
        for suffix in ("hr", "hr_time")
    }
    payload = {
        "experiment": "e1", "tag": tag, "horizon_min": horizon,
        "clean_upper_bound": clean, "n_rows_dropped_nan": dropped,
        "arms": arms, "extra_bootstrap_vs_logreg_time": extra,
    }
    name = f"e1_{tag}_{'clean_' if clean else ''}h{horizon}.json"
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
