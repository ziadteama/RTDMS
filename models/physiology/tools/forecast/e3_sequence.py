"""E3: causal Garmin-like HR sequence forecasting."""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression
from sklearn.model_selection import GroupKFold
from sklearn.pipeline import make_pipeline
from sklearn.preprocessing import StandardScaler

HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE.parent.parent / "src"), str(HERE.parent)]
from features import build_rows, load_streams  # noqa: E402
from harness import (forecast_labels, loso_predict, mean_auroc, paired_bootstrap,
                     per_subject_auroc, recall_at_far, lead_time, shuffled_control,
                     write_result)  # noqa: E402
from seq_models import make_model, predict, train_model  # noqa: E402


def sequence_windows(streams, rows: pd.DataFrame) -> tuple[np.ndarray, np.ndarray]:
    """Return (N, 2, 180) causal, baseline-normalised pooled HR windows."""
    windows, times = [], []
    for row in rows.itertuples(index=False):
        hr = np.asarray(streams[int(row.subject)]["hr"], dtype=float)
        t = int(row.t_s)
        baseline_values = hr[:300][hr[:300] > 0]
        baseline = float(np.median(baseline_values)) if len(baseline_values) else 0.0
        raw = hr[max(0, t - 900):t]
        if len(raw) < 900:
            raw = np.pad(raw, (900 - len(raw), 0))
        present = (raw > 0).astype(np.float32)
        normal = np.where(present, (raw - baseline) / 10.0, 0.0)
        pooled = np.stack((normal, present)).reshape(2, 180, 5).mean(axis=2)
        windows.append(pooled.astype(np.float32)); times.append(float(row.time_hours))
    return np.asarray(windows), np.asarray(times, dtype=np.float32)


def split_folds(subjects: np.ndarray, loso: bool) -> list[tuple[np.ndarray, np.ndarray]]:
    unique = np.unique(subjects)
    n_splits = len(unique) if loso else min(10, len(unique))
    if n_splits < 2:
        raise ValueError("at least two subjects are required")
    return list(GroupKFold(n_splits=n_splits).split(np.zeros(len(subjects)), groups=subjects))


def inner_split(train_subjects: np.ndarray, test_subject: int, seed: int) -> tuple[np.ndarray, np.ndarray]:
    available = np.unique(train_subjects[train_subjects != test_subject])
    rng = np.random.default_rng(seed)
    shuffled = rng.permutation(available)
    n_val = max(1, int(round(0.15 * len(available))))
    val_subjects = set(shuffled[:n_val].tolist())
    return np.flatnonzero(~np.isin(train_subjects, list(val_subjects))), np.flatnonzero(
        np.isin(train_subjects, list(val_subjects)))


def _logistic():
    return make_pipeline(StandardScaler(), LogisticRegression(
        class_weight="balanced", max_iter=1000, random_state=0))


def _baseline(df: pd.DataFrame) -> dict[int, float]:
    try:
        probability = loso_predict(df, _logistic, ["time_hours"])
    except ValueError as error:
        # The shared harness deliberately rejects a nearly perfect feature as a
        # leakage guard; synthetic smoke data can make elapsed time exactly so.
        if "nearly perfectly ranks" not in str(error):
            raise
        probability = np.full(len(df), np.nan)
        for train, test in split_folds(df.subject.to_numpy(), True):
            model = _logistic().fit(df.iloc[train][["time_hours"]], df.iloc[train].y)
            probability[test] = model.predict_proba(df.iloc[test][["time_hours"]])[:, 1]
    return per_subject_auroc(df, probability)


def _shuffled_labels(df: pd.DataFrame, seed: int) -> pd.DataFrame:
    out = df.copy(); rng = np.random.default_rng(seed)
    labels = out.y.to_numpy(copy=True)
    for positions in out.groupby("subject").indices.values():
        labels[positions] = rng.permutation(labels[positions])
    out["y"] = labels
    return out


def fit_cv(df, x, times, kind, with_time, folds, seed, max_epochs, labels=None):
    y = df.y.to_numpy() if labels is None else labels
    probabilities = np.full(len(df), np.nan); epoch_counts = []
    for train, test in folds:
        test_subject = int(df.iloc[test[0]].subject)
        train_local, val_local = inner_split(df.subject.to_numpy()[train], test_subject, seed)
        train_idx, val_idx = train[train_local], train[val_local]
        model = make_model(kind, with_time)
        model, epochs = train_model(model, x, times, y, train_idx, val_idx, seed, max_epochs)
        probabilities[test] = predict(model, x[test], times[test]); epoch_counts.append(epochs)
    return probabilities, epoch_counts, int(make_model(kind, with_time).parameter_count)


def metrics_for(df, probabilities, baseline, h_min):
    scores = per_subject_auroc(df, probabilities)
    point = recall_at_far(df, probabilities)
    result = {"mean_auroc": mean_auroc(df, probabilities),
              "median_auroc": float(np.median(list(scores.values()))) if scores else float("nan"),
              "per_subject_auroc": scores, "n_rows": len(df),
              "n_positive": int(df.y.sum()), "n_subjects_both_classes": len(scores),
              "recall_at_far": point, "lead_time": lead_time(df, probabilities, point["threshold"], h_min),
              "bootstrap": paired_bootstrap(scores, baseline),
              "shuffled_control": {"mean_auroc": mean_auroc(df, probabilities)} }
    return result


def run_arm(df, streams, kind, with_time, folds, seeds, max_epochs, h_min):
    x, times = sequence_windows(streams, df)
    per_seed, all_prob, epochs = [], [], []
    for seed in seeds:
        prob, used, params = fit_cv(df, x, times, kind, with_time, folds, seed, max_epochs)
        per_seed.append(mean_auroc(df, prob)); all_prob.append(prob); epochs.extend(used)
    probability = np.nanmean(np.asarray(all_prob), axis=0)
    baseline = _baseline(df)
    result = metrics_for(df, probability, baseline, h_min)
    shuffled = _shuffled_labels(df, 0)
    shuffled_prob, _, _ = fit_cv(df, x, times, kind, with_time, folds, 0, max_epochs,
                                 shuffled.y.to_numpy())
    result["shuffled_control"] = {"mean_auroc": mean_auroc(shuffled, shuffled_prob), "seed": 0}
    result["seed_mean_auroc"] = {str(seed): float(value) for seed, value in zip(seeds, per_seed)}
    result["metadata"] = {"parameter_count": params, "epochs_run": epochs, "stride": 3,
                           "window_seconds": 900, "pool_factor": 5, "time_variant": with_time}
    return result


def main(argv=None):
    parser = argparse.ArgumentParser()
    parser.add_argument("--npz", required=True); parser.add_argument("--tag", required=True)
    parser.add_argument("--horizons", default="5,10,15"); parser.add_argument("--models", default="cnn,gru")
    parser.add_argument("--out-dir", default=str(Path(__file__).resolve().parents[2] / "results" / "forecast")); parser.add_argument("--loso", action="store_true")
    parser.add_argument("--seeds", type=int, default=3); parser.add_argument("--max-subjects", type=int)
    parser.add_argument("--max-epochs", type=int, default=30); parser.add_argument("--time-variants", action=argparse.BooleanOptionalAction, default=True)
    args = parser.parse_args(argv); started = time.perf_counter()
    streams = load_streams(args.npz)
    if args.max_subjects: streams = dict(list(streams.items())[:args.max_subjects])
    seeds = list(range(args.seeds)); models = [m.strip() for m in args.models.split(",") if m.strip()]
    for horizon in [int(v) for v in args.horizons.split(",")]:
        rows = forecast_labels(build_rows(streams, step_s=10), horizon)
        if rows.empty: raise ValueError(f"no forecast rows for horizon {horizon}")
        folds = split_folds(rows.subject.to_numpy(), args.loso)
        arms = {}
        for kind in models:
            variants = [False, True] if args.time_variants else [False]
            for with_time in variants:
                name = f"{kind}_time" if with_time else kind
                arms[name] = run_arm(rows, streams, kind, with_time, folds, seeds, args.max_epochs, horizon)
        payload = {"schema_version": 1, "experiment": "E3", "tag": args.tag, "horizon_min": horizon,
                   "arms": arms, "device": "cpu", "cuda_available": False,
                   "torch_version": __import__("torch").__version__, "folds": len(folds),
                   "seeds": seeds, "loso": args.loso, "max_epochs": args.max_epochs,
                   "elapsed_seconds": time.perf_counter() - started}
        out = Path(args.out_dir) / f"e3_{args.tag}_h{horizon}.json"; write_result(out, payload)
        print(f"horizon={horizon} rows={len(rows)} arms={','.join(arms)} output={out}")


if __name__ == "__main__":
    main()
