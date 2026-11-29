"""Subject-level discrimination, paired uncertainty, and warning metrics."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.metrics import roc_auc_score

_TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_TOOLS.parent / "src"), str(_TOOLS)]

from mpddf_score import paired_bootstrap as _score_bootstrap  # noqa: E402

BOOTSTRAP_DRAWS = 5000
BOOTSTRAP_SEED = 42


def per_subject_auroc(df: pd.DataFrame, prob: np.ndarray) -> dict[int, float]:
    scored = df[["subject", "y"]].assign(prob=np.asarray(prob, dtype=float))
    scored = scored.loc[np.isfinite(scored.prob)]
    return {
        int(sid): float(roc_auc_score(group.y, group.prob))
        for sid, group in scored.groupby("subject") if group.y.nunique() == 2
    }


def mean_auroc(df: pd.DataFrame, prob: np.ndarray) -> float:
    scores = per_subject_auroc(df, prob)
    return float(np.mean(list(scores.values()))) if scores else float("nan")


def paired_bootstrap(
    model: dict, baseline: dict, draws: int = BOOTSTRAP_DRAWS, seed: int = BOOTSTRAP_SEED
) -> dict:
    subjects = sorted(model.keys() & baseline.keys())
    model_scores = np.array([model[sid] for sid in subjects], dtype=float)
    baseline_scores = np.array([baseline[sid] for sid in subjects], dtype=float)
    scores = {
        "model": model_scores, "baseline": baseline_scores, "diff": model_scores - baseline_scores,
    }
    if draws <= 0:
        raise ValueError("draws must be positive")
    if not subjects:
        intervals = {name: [float("nan")] * 2 for name in scores}
    elif (draws, seed) == (BOOTSTRAP_DRAWS, BOOTSTRAP_SEED):
        reference = _score_bootstrap(model_scores, baseline_scores)
        intervals = dict(zip(scores, (reference["hr"], reference["time"],
                                     reference["hr_minus_time"]), strict=True))
    else:
        indices = np.random.default_rng(seed).integers(0, len(subjects), size=(draws, len(subjects)))
        intervals = {
            name: np.quantile(values[indices].mean(axis=1), [0.025, 0.975]).tolist()
            for name, values in scores.items()
        }
    return {
        "n_subjects": len(subjects),
        **{f"mean_{name}": float(values.mean()) if subjects else float("nan")
           for name, values in scores.items()},
        **{f"ci_{name}": interval for name, interval in intervals.items()},
    }


def recall_at_far(df: pd.DataFrame, prob: np.ndarray, far: float = 0.05) -> dict:
    """Set the pooled negative quantile and count all ties as alarms."""
    prob = np.asarray(prob, dtype=float)
    finite = np.isfinite(prob)
    negative = prob[finite & (df.y.to_numpy() == 0)]
    positive = prob[finite & (df.y.to_numpy() == 1)]
    threshold = float(np.quantile(negative, 1 - far)) if negative.size else float("nan")
    return {
        "threshold": threshold,
        "recall": float(np.mean(positive >= threshold)) if positive.size and negative.size
        else float("nan"),
        "actual_far": float(np.mean(negative >= threshold)) if negative.size else float("nan"),
    }


def lead_time(df: pd.DataFrame, prob: np.ndarray, threshold: float, h_min: int) -> dict:
    """Summarize first alarms per event in a frame already labeled for h_min."""
    scored = df[["subject", "t_s", "onset_s", "y"]].assign(prob=np.asarray(prob, dtype=float))
    positive = scored.loc[scored.y == 1]
    event_index = positive.groupby(["subject", "onset_s"]).size().index
    alarms = positive.loc[positive.prob >= threshold]
    first_alarms = alarms.groupby(["subject", "onset_s"]).t_s.min().reindex(event_index)
    leads = first_alarms.index.get_level_values("onset_s") - first_alarms
    detected = int(leads.count())
    return {
        "n_events": len(first_alarms),
        "n_detected": detected,
        "median_lead_s": float(leads.median()) if detected else float("nan"),
    }
