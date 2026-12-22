"""Part 3, heart rate: drowsiness from ECG heart rate / HRV on MPD-DF, every model on the same windows.

Data: MPD-DF raw release (figshare 10.6084/m9.figshare.28455737, CC BY 4.0), downloaded 13 Dec
2026 to D:/rtdms-data/mpddf (50 participants: PSG .edf ECG + physician EEG annotations).
Windows: the repo's own tools (read-only) -- models/physiology/tools/mpddf_pilot.py builds 60 s
windows every 5 s through the Pi's RrHrv code; mpddf_score.prepare() keeps the shipped protocol:
first 5 min (baseline) dropped, purity >= 0.8, awake (0) vs drowsy (label >= 2), label 1 dropped.
Evaluation: leave-one-driver-out (LODO). Threshold 0.7 for every learned row = the shipped
hr_shadow_mpddf_v1 threshold. The WESAD model is applied as shipped (its own threshold 0.5).

Rows:
  never alert                      baseline
  BEFORE: WESAD stress model       models/physiology/models/fatigue_wesad_v1.json (7 HRV features,
                                   trained on WESAD stress; the model the project started with)
  drive time only (LR)             hours into the drive; the control the doctor's protocol needs
  HR only (LR) = AFTER, shipped    hr_delta_bpm + hr_trend_bpm_per_10min (hr_shadow_mpddf_v1)
  HR + time (LR)
  HRV features (LR)                the 7 Pi features, baseline-normalised per driver
  HRV features (random forest)     same features, 300 trees

False alarms: a run of consecutive alerting windows is one alert; an alert that starts in an awake
window is a false alarm. FA/h = false alarms / hours of eligible windows (5 s step).

python physio_eval.py   (venv with mne, neurokit2, scikit-learn, pandas) -> out/physio.json
"""
from __future__ import annotations

import json
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np
import pandas as pd

HERE = Path(__file__).resolve().parent
PHYS = HERE.parents[3] / "physiology"
sys.path.insert(0, str(PHYS / "src"))
sys.path.insert(0, str(PHYS / "tools"))
DATA = Path("D:/rtdms-data/mpddf")
WIN = Path("D:/rtdms-data/fair_eval/mpddf_windows.csv")
THR = 0.7
HRV = ["mean_hr_bpm", "hr_slope_bpm_per_min", "median_ibi_ms", "log_rmssd", "sdnn_ms", "pnn50", "cvnn"]


def one(sid):
    import mpddf_pilot as P
    try:
        return P.windows_for_subject(sid, DATA)
    except Exception as e:  # noqa: BLE001
        print(f"S{sid:02d} failed: {e}", flush=True)
        return pd.DataFrame()


def build():
    if WIN.exists():
        return pd.read_csv(WIN)
    sids = [s for s in range(1, 51) if (DATA / f"MPDDF_raw_{s:02d}_PSG.edf").exists()
            and (DATA / f"MPDDF_raw_{s:02d}_Annotation.txt").exists()]
    with ProcessPoolExecutor(12) as ex:
        df = pd.concat(list(ex.map(one, sids)), ignore_index=True)
    WIN.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(WIN, index=False)
    return df


def lodo(d, make, cols):
    prob = np.full(len(d), np.nan)
    for s in sorted(d.subject.unique()):
        tr, te = (d.subject != s).to_numpy(), (d.subject == s).to_numpy()
        if d.y[tr].nunique() < 2:
            continue
        prob[te] = make().fit(d.loc[tr, cols], d.y[tr]).predict_proba(d.loc[te, cols])[:, 1]
    return prob


def row(name, stage, d, prob, thr, src):
    from sklearn.metrics import roc_auc_score
    pred = np.nan_to_num(prob, nan=0.0) >= thr
    y = d.y.to_numpy().astype(bool)
    tp, fp = int((pred & y).sum()), int((pred & ~y).sum())
    fn, tn = int((~pred & y).sum()), int((~pred & ~y).sum())
    pr = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else 0.0
    f1 = 2 * pr * rc / (pr + rc) if pr and rc else 0.0
    fa = 0
    for _, g in d.assign(p=pred).groupby("subject"):
        p = g.sort_values("t_s")
        on = p.p.to_numpy() & ~np.r_[False, p.p.to_numpy()[:-1]]
        fa += int((on & (p.y.to_numpy() == 0)).sum())
    hours = len(d) * 5 / 3600
    aucs = [roc_auc_score(g.y, prob[g.index]) for _, g in d.groupby("subject")
            if g.y.nunique() == 2 and np.isfinite(prob[g.index]).all() and np.ptp(prob[g.index]) > 0]
    r = lambda x: None if x is None else round(float(x), 3)  # noqa: E731
    return dict(model=name, stage=stage, windows=len(d), TP=tp, FP=fp, FN=fn, TN=tn,
                accuracy=r((tp + tn) / len(d)), precision=r(pr), recall=r(rc), F1=r(f1),
                false_alarm_rate=r(fp / (fp + tn)), false_alarms=fa, hours=round(hours, 2),
                false_alarms_per_h=round(fa / hours, 2), per_driver_auroc_mean=r(np.mean(aucs)) if aucs else None,
                drivers_auroc=len(aucs), threshold=thr, threshold_source=src)


def _stub_hist_gbm():
    """Windows App Control blocks sklearn's histogram-GBM DLL, which sklearn.ensemble imports on load.
    The random forest does not use it, so a stub module stands in for it."""
    import types
    name = "sklearn.ensemble._hist_gradient_boosting.gradient_boosting"
    m = types.ModuleType(name)
    m.HistGradientBoostingClassifier = type("HistGradientBoostingClassifier", (), {})
    m.HistGradientBoostingRegressor = type("HistGradientBoostingRegressor", (), {})
    sys.modules.setdefault(name, m)


def main():
    _stub_hist_gbm()
    from mpddf_score import prepare
    from sklearn.ensemble import RandomForestClassifier
    from sklearn.linear_model import LogisticRegression
    from sklearn.pipeline import make_pipeline
    from sklearn.preprocessing import StandardScaler

    raw = build()
    d = prepare(raw)
    # per-driver baseline normalisation of the 7 HRV features (first 5 min, before exclusions)
    z = raw.copy()
    for _, g in raw.groupby("subject"):
        ref = g[g.t_s <= g.t_s.min() + 300]
        z.loc[g.index, HRV] = (g[HRV] - ref[HRV].mean()) / ref[HRV].std().replace(0, 1e-9)
    key = ["subject", "t_s"]
    d = d.merge(z[key + HRV].rename(columns={c: "z_" + c for c in HRV}), on=key, how="left")
    zc = ["z_" + c for c in HRV]
    d = d[np.isfinite(d[zc]).all(1)].reset_index(drop=True)
    lr = lambda: make_pipeline(StandardScaler(), LogisticRegression(  # noqa: E731
        max_iter=1000, class_weight="balanced", random_state=0))
    rf = lambda: RandomForestClassifier(n_estimators=300, min_samples_leaf=5,  # noqa: E731
                                        class_weight="balanced", n_jobs=-1, random_state=0)
    w = json.loads((PHYS / "models" / "fatigue_wesad_v1.json").read_text())
    x = (d[HRV].to_numpy() - np.array(w["means"])) / np.array(w["scales"])
    p_wesad = 1 / (1 + np.exp(-(x @ np.array(w["coefficients"]) + w["intercept"])))
    rows = [
        row("never alert", "baseline", d, np.zeros(len(d)), 0.5, "-"),
        row("WESAD stress model (7 HRV features)", "BEFORE (model the project started with)", d,
            p_wesad, w["threshold"], "shipped with the model"),
        row("drive time only (LR)", "control", d, lodo(d, lr, ["time_hours"]), THR, "shipped 0.7"),
        row("HR only (LR) = hr_shadow_mpddf_v1", "AFTER (shipped, shadow only)", d,
            lodo(d, lr, ["hr_delta_bpm", "hr_trend_bpm_per_10min"]), THR, "shipped 0.7"),
        row("HR + drive time (LR)", "after", d,
            lodo(d, lr, ["hr_delta_bpm", "hr_trend_bpm_per_10min", "time_hours"]), THR, "shipped 0.7"),
        row("HRV features (LR)", "after", d, lodo(d, lr, zc), THR, "shipped 0.7"),
        row("HRV features (random forest)", "after", d, lodo(d, rf, zc), THR, "shipped 0.7"),
    ]
    out = dict(data=str(DATA), drivers_in_data=int(raw.subject.nunique()),
               drivers_scored=int(d.subject.nunique()), windows=len(d), positives=int(d.y.sum()),
               hours=round(len(d) * 5 / 3600, 2), rows=rows)
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "physio.json").write_text(json.dumps(out, indent=1))
    for r in rows:
        print(f"{r['model'][:36]:36s} TP {r['TP']} FP {r['FP']} FN {r['FN']} TN {r['TN']} acc {r['accuracy']} "
              f"P {r['precision']} R {r['recall']} F1 {r['F1']} FA/h {r['false_alarms_per_h']} AUROC {r['per_driver_auroc_mean']}")
    print({k: v for k, v in out.items() if k != "rows"})


if __name__ == "__main__":
    main()
