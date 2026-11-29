"""Shared offline forecasting evaluation for Garmin-like HR experiment arms."""

from __future__ import annotations

import json
import math
import platform
import sys
from pathlib import Path

import numpy as np
import pandas as pd
import sklearn

_TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_TOOLS.parent / "src"), str(_TOOLS)]

from metrics import (  # noqa: E402
    BOOTSTRAP_DRAWS,
    BOOTSTRAP_SEED,
    lead_time,
    mean_auroc,
    paired_bootstrap,
    per_subject_auroc,
    recall_at_far,
    row_thresholds,
)
from mpddf_pilot import loso  # noqa: E402

__all__ = [
    "forecast_labels", "loso_predict", "assert_no_leak", "per_subject_auroc", "mean_auroc",
    "paired_bootstrap", "recall_at_far", "row_thresholds", "lead_time", "shuffled_control", "run_arm",
    "write_result",
]

_FORBIDDEN = {"y", "onset_s", "unknown_s", "now_awake"}


def forecast_labels(df: pd.DataFrame, h_min: int) -> pd.DataFrame:
    awake = df.loc[df.now_awake].copy()
    horizon_s = 60 * h_min
    # Symmetric censoring: both classes need a fully observed horizon (no bad label or
    # recording end inside it), otherwise positives would be enriched near unobserved spans.
    observed = awake.unknown_s - awake.t_s > horizon_s
    awake["y"] = (awake.onset_s - awake.t_s <= horizon_s).astype(int)
    return awake.loc[observed].reset_index(drop=True)


def assert_no_leak(df: pd.DataFrame, cols) -> None:
    """Reject label-derived names and features that nearly perfectly rank y."""
    both = int((df.groupby("subject").y.nunique() == 2).sum())
    y = df.y.to_numpy()
    for col in cols:
        name = col.lower() if isinstance(col, str) else ""
        if name in _FORBIDDEN or name.startswith(("label", "y_")):
            raise ValueError(f"Label or future feature: {col}")
        if df.empty:
            continue
        values = df[col].to_numpy()
        if np.array_equal(values, y):
            raise ValueError(f"Feature is identical to the target: {col}")
        numeric = pd.to_numeric(df[col], errors="coerce").to_numpy(dtype=float, na_value=np.nan)
        scores = per_subject_auroc(df, numeric)
        if both and len(scores) == both and all(max(auc, 1 - auc) > 0.999 for auc in scores.values()):
            raise ValueError(f"Feature nearly perfectly ranks the target within subjects: {col}")


def loso_predict(df: pd.DataFrame, make_model, cols) -> np.ndarray:
    """Return probabilities in input row order, fitting each pipeline only on its fold."""
    cols = list(cols)
    assert_no_leak(df, cols)
    if df.y.nunique() < 2 or df.subject.nunique() < 2:
        return np.full(len(df), np.nan)
    _, _, prob = loso(df, make_model, cols)
    return prob


def shuffled_control(df: pd.DataFrame, make_model, cols, seed: int = 0) -> dict:
    rng = np.random.default_rng(seed)
    shuffled = df.copy()
    y = df.y.to_numpy(copy=True)
    for positions in df.groupby("subject").indices.values():
        y[positions] = rng.permutation(y[positions])
    shuffled["y"] = y
    prob = loso_predict(shuffled, make_model, cols)
    return {"mean_auroc": mean_auroc(shuffled, prob)}


def run_arm(
    df: pd.DataFrame, make_model, cols, baseline_per_subject: dict | None, h_min: int,
    seed: int = 0,
) -> dict:
    cols = list(cols)
    prob = loso_predict(df, make_model, cols)
    scores = per_subject_auroc(df, prob)
    values = list(scores.values())
    operating_point = recall_at_far(df, prob)
    thresholds = row_thresholds(df, prob)
    result = {
        "mean_auroc": float(np.mean(values)) if values else float("nan"),
        "median_auroc": float(np.median(values)) if values else float("nan"),
        "per_subject_auroc": scores,
        "n_rows": len(df),
        "n_positive": int((df.y == 1).sum()),
        "n_subjects_both_classes": len(scores),
        "recall_at_far": operating_point,
        "lead_time": lead_time(df, prob, thresholds, h_min),
        "shuffled_control": shuffled_control(df, make_model, cols, seed=seed),
        "metadata": {"seeds": {"shuffled_control": seed}},
    }
    if baseline_per_subject is not None:
        result["bootstrap"] = paired_bootstrap(scores, baseline_per_subject)
        result["metadata"]["seeds"]["bootstrap"] = BOOTSTRAP_SEED
        result["metadata"]["bootstrap_draws"] = BOOTSTRAP_DRAWS
    return result


def _json_value(value):
    if isinstance(value, np.ndarray):
        raise ValueError("Result contains a numpy array")
    if isinstance(value, dict):
        return {key: _json_value(item) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        if len(value) > 200:
            raise ValueError("Result contains a sequence longer than 200 elements")
        return [_json_value(item) for item in value]
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and not math.isfinite(value):
        return None
    return value


def write_result(path: str | Path, payload: dict) -> None:
    """Write a summary with dependency versions and caller-supplied seeds."""
    result = _json_value(payload)
    metadata = result.setdefault("metadata", {})
    metadata.setdefault("seeds", result.get("seeds", {}))
    metadata.update({
        "numpy": np.__version__, "pandas": pd.__version__, "sklearn": sklearn.__version__,
        "python": platform.python_version(),
    })
    output = json.dumps(result, sort_keys=True, indent=2, allow_nan=False) + "\n"
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(output, encoding="utf-8")
