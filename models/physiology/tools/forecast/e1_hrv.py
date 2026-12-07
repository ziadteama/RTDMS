"""E1 HRV: forecast drowsiness from Garmin-like RR streams."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import pandas as pd

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE)]

from e1_forecast import HR_COLUMNS, _hgb, _logreg  # noqa: E402
from features import build_rows, load_streams  # noqa: E402
from harness import forecast_labels, run_arm, write_result  # noqa: E402
from hrv_features import HRV_COLUMNS, hrv_rows  # noqa: E402

_TIME = ["time_hours"]


def _parse_horizons(value: str) -> list[int]:
    horizons = [int(item) for item in value.split(",") if item.strip()]
    if not horizons or any(item <= 0 for item in horizons):
        raise ValueError("horizons must be a comma-separated list of positive minutes")
    return horizons


def _skip(frame: pd.DataFrame, reason: str) -> dict:
    return {"skipped": reason, "n_rows": len(frame)}


def _arms(frame: pd.DataFrame, family: str, horizon: int) -> dict:
    make_model = _logreg if family == "logreg" else _hgb
    columns = {
        "time": _TIME,
        "hrv": HRV_COLUMNS,
        "hrv_time": HRV_COLUMNS + _TIME,
        "hr_hrv_time": HR_COLUMNS + HRV_COLUMNS + _TIME,
    }
    both = int((frame.groupby("subject").y.nunique() == 2).sum())
    if len(frame) < 2 or both < 5:
        return {f"{family}_{name}": _skip(
                    frame, f"only {both} subjects with both classes (need 5)")
                for name in columns}
    output = {}
    baseline = run_arm(frame, make_model, _TIME, None, horizon, seed=0)
    output[f"{family}_time"] = baseline
    for name, feature_columns in columns.items():
        if name == "time":
            continue
        output[f"{family}_{name}"] = run_arm(
            frame, make_model, feature_columns, baseline["per_subject_auroc"], horizon, seed=0,
        )
    return output


def _evaluate(frame: pd.DataFrame, hrv: pd.DataFrame, horizon: int, tag: str,
              clean: bool, out_dir: Path) -> None:
    merged = frame.merge(hrv, on=["subject", "t_s"], how="left")
    merged = merged.dropna(subset=HR_COLUMNS).reset_index(drop=True)
    complete = merged.dropna(subset=HRV_COLUMNS).reset_index(drop=True)
    row_sets = {
        "complete": {"n_rows": len(complete), "arms": {
            **_arms(complete, "logreg", horizon), **_arms(complete, "hgb", horizon),
        }},
        "hgb_all": {"n_rows": len(merged), "arms": _arms(merged, "hgb", horizon)},
    }
    usable = int(merged["rmssd_ms"].notna().sum())
    subjects = int(merged.loc[merged.rmssd_ms.notna(), "subject"].nunique())
    payload = {
        "experiment": "e1_hrv", "label": "added after start (user asked about HRV)",
        "tag": tag, "horizon_min": horizon, "clean_upper_bound": clean,
        "usable_hrv_rows": usable, "n_rows_hr_complete": len(merged),
        "subjects_with_usable_hrv": subjects, "row_sets": row_sets,
    }
    name = f"e1hrv_{tag}_{'clean_' if clean else ''}h{horizon}.json"
    write_result(out_dir / name, payload)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--npz", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--horizons", default="5,10,15")
    parser.add_argument("--out-dir", type=Path,
                        default=Path(__file__).resolve().parents[2] / "results" / "forecast")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--max-subjects", type=int)
    args = parser.parse_args(argv)
    streams = load_streams(args.npz)
    if args.max_subjects is not None:
        streams = dict(list(streams.items())[:args.max_subjects])
    hrv = hrv_rows(streams, step_s=10, clean=args.clean)
    for horizon in _parse_horizons(args.horizons):
        frame = forecast_labels(build_rows(streams, step_s=10, clean=args.clean), horizon)
        _evaluate(frame, hrv, horizon, args.tag, args.clean, args.out_dir)


if __name__ == "__main__":
    main()
