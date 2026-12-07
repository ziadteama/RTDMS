"""SECONDARY analysis (not the pre-registered rule): pooled out-of-fold metrics for E1/E2 arms.

Within-subject AUROC favours time-only because fatigue rises monotonically in a drive. Here
the same LOSO out-of-fold predictions are pooled across held-out drivers: pooled AUROC,
recall at 5% false alarms, median lead time, and a paired subject bootstrap (5000 draws,
seed 42) of pooled AUROC, arm minus the time-only arm of the same model family.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np
from sklearn.metrics import roc_auc_score

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE.parent), str(_HERE)]

from e1_forecast import HR_COLUMNS, TIME_COLUMNS, _hgb, _logreg, _rows  # noqa: E402
from e2_detrend import FoldLocalDetrendedLogReg  # noqa: E402
from harness import lead_time, loso_predict, recall_at_far, row_thresholds, write_result  # noqa: E402

DRAWS, SEED = 5000, 42


def _pooled(parts: list[tuple[np.ndarray, np.ndarray]], picks: np.ndarray) -> float:
    y = np.concatenate([parts[i][0] for i in picks])
    p = np.concatenate([parts[i][1] for i in picks])
    return float(roc_auc_score(y, p)) if 0 < y.sum() < len(y) else float("nan")


def _bootstrap(parts_a, parts_b) -> dict:
    """Paired subject resampling of pooled AUROC: arm a minus arm b."""
    rng = np.random.default_rng(SEED)
    n = len(parts_a)
    diffs = []
    for _ in range(DRAWS):
        picks = rng.integers(0, n, n)
        diffs.append(_pooled(parts_a, picks) - _pooled(parts_b, picks))
    diffs = np.asarray(diffs)
    diffs = diffs[np.isfinite(diffs)]
    return {"mean_diff": float(diffs.mean()), "ci_diff": np.quantile(diffs, [0.025, 0.975]).tolist()}


def _arms(frame) -> dict:
    both = HR_COLUMNS + TIME_COLUMNS
    e2 = ["hr_delta_bpm", "time_hours"]
    return {
        "logreg_time": (_logreg, TIME_COLUMNS), "logreg_hr": (_logreg, HR_COLUMNS),
        "logreg_hr_time": (_logreg, both), "hgb_time": (_hgb, TIME_COLUMNS),
        "hgb_hr": (_hgb, HR_COLUMNS), "hgb_hr_time": (_hgb, both),
        "e2_resid": (lambda: FoldLocalDetrendedLogReg(False), e2),
        "e2_resid_time": (lambda: FoldLocalDetrendedLogReg(True), e2),
    }


def run(npz: Path, tag: str, horizon: int, clean: bool, out_dir: Path) -> None:
    frame, _ = _rows(npz, horizon, clean, None)
    results, parts = {}, {}
    for name, (make_model, cols) in _arms(frame).items():
        prob = loso_predict(frame, make_model, cols)
        ok = np.isfinite(prob)
        point = recall_at_far(frame, prob)
        thresholds = row_thresholds(frame, prob)
        results[name] = {
            "pooled_auroc": float(roc_auc_score(frame.y[ok], prob[ok])),
            "recall_at_5pct_far": point,
            "lead_time": lead_time(frame, prob, thresholds, horizon),
        }
        parts[name] = [(g.y.to_numpy(), prob[g.index.to_numpy()])
                       for _, g in frame.groupby("subject")]
    pairs = {"logreg_hr_time": "logreg_time", "logreg_hr": "logreg_time",
             "hgb_hr_time": "hgb_time", "hgb_hr": "hgb_time",
             "e2_resid": "logreg_time", "e2_resid_time": "logreg_time"}
    for arm, base in pairs.items():
        results[arm]["pooled_bootstrap_vs_" + base] = _bootstrap(parts[arm], parts[base])
    suffix = "clean_" if clean else ""
    write_result(out_dir / f"secondary_{tag}_{suffix}h{horizon}.json", {
        "analysis": "SECONDARY pooled out-of-fold (not the pre-registered rule)",
        "tag": tag, "horizon_min": horizon, "clean_upper_bound": clean, "arms": results})


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--npz", type=Path, required=True)
    parser.add_argument("--tag", required=True)
    parser.add_argument("--horizons", default="5,10,15")
    parser.add_argument("--clean", action="store_true")
    parser.add_argument("--out-dir", type=Path,
                        default=Path(__file__).resolve().parents[2] / "results" / "forecast")
    args = parser.parse_args()
    for h in (int(v) for v in args.horizons.split(",")):
        run(args.npz, args.tag, h, args.clean, args.out_dir)


if __name__ == "__main__":
    main()
