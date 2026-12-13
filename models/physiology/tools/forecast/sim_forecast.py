"""Export leave-one-subject-out forecast traces for the supervisor replay page.

Same rows, columns and logistic pipeline as e1_forecast.py. For each showcase driver the
model is fitted on every *other* driver's eligible rows, then predicts every 10 s of that
driver's drive (including moments the experiment does not score, so the line is continuous).
Alarm threshold = 5 % false-alarm rate on other drivers' out-of-fold negatives (metrics.py).

  ~/.venvs/mpddf/bin/python tools/forecast/sim_forecast.py \
      --npz /home/teama/data/mpddf_garmin_5.npz --out /path/forecast.json --subjects 45,21,13,50,1
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE.parent), str(_HERE)]

from e1_forecast import HR_COLUMNS, TIME_COLUMNS, _logreg  # noqa: E402
from features import build_rows, load_streams  # noqa: E402
from harness import forecast_labels, loso_predict  # noqa: E402
from metrics import per_subject_auroc, row_thresholds  # noqa: E402

ARMS = {"hr": HR_COLUMNS, "time": TIME_COLUMNS, "both": HR_COLUMNS + TIME_COLUMNS}
HORIZONS = (5, 10, 15)


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--npz", type=Path, required=True)
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--subjects", required=True)
    a = ap.parse_args()
    show = [int(s) for s in a.subjects.split(",")]
    rows = build_rows(load_streams(a.npz), step_s=10).dropna(subset=HR_COLUMNS)
    rows = rows.reset_index(drop=True)
    out: dict = {"horizons": list(HORIZONS), "drivers": {}}
    for sid in show:
        mine = rows[rows.subject == sid]
        out["drivers"][sid] = {"t": mine.t_s.astype(int).tolist()}
    for h in HORIZONS:
        train = forecast_labels(rows, h)
        for arm, cols in ARMS.items():
            oof = loso_predict(train, _logreg, cols)
            thr = row_thresholds(train, oof)
            auc = per_subject_auroc(train, oof)
            mean = float(np.mean(list(auc.values())))
            out.setdefault("summary", {}).setdefault(str(h), {})[arm] = round(mean, 3)
            for sid in show:
                mine = rows[rows.subject == sid]
                model = _logreg().fit(train.loc[train.subject != sid, cols],
                                      train.loc[train.subject != sid, "y"])
                p = model.predict_proba(mine[cols])[:, 1]
                held = train.subject == sid
                # Sanity: predictions on scored rows equal the experiment's out-of-fold ones.
                scored = mine.t_s.isin(train.loc[held, "t_s"]).to_numpy()
                assert np.allclose(p[scored], oof[held.to_numpy()]), (sid, h, arm)
                d = out["drivers"][sid]
                d.setdefault(str(h), {})[arm] = {
                    "p": np.round(p, 3).tolist(),
                    "thr": round(float(thr[held.to_numpy()][0]), 3) if held.any() else None,
                    "auroc": None if sid not in auc else round(float(auc[sid]), 3),
                }
            print(f"h={h} {arm}: mean AUROC {mean:.3f}", flush=True)
    a.out.write_text(json.dumps(out, separators=(",", ":")))
    print(f"wrote {a.out}")


if __name__ == "__main__":
    main()
