"""The models/eating package (MobileNetV3 NORMAL/EATING/DRINKING frame classifier, branch
phone/eating-mnv3) scored on the SAME 276 SynDD-test clips and the SAME counting rule as Part 2.

Its own runs saved per-frame probabilities on the SynDD test streams (10 fps, same rear-view
videos, video time), so nothing is re-inferred: the saved probabilities go through the package's
own TemporalFilter (source extracted read-only from phone/eating-mnv3 to
D:/rtdms-data/fair_eval/eating_src) with each version's frozen config, and the resulting alert
intervals are scored with common.score.

  v2 (+ OOF GRU)  models/eating/runs/final_test/probs.csv  config: inference_v3_product.yaml in
                  runs/mnv3_v3 = the frozen v2 product file (eating_v2.onnx + eating_gru_v2.onnx)
                  DRINKING enter 0.6 (EATING 0.7 for the eating table; disabled in the product)
  v3 (product)    runs/mnv3_v3/streams_test/probs.csv      DRINKING 0.6, EATING 0.7
  v6              runs/mnv3_v6/streams_test/probs.csv      DRINKING 0.7, EATING 0.9
All: ema 0.3 s, min_on 0.4 s, exit 0.35, min_off 0.8 s (frozen on validation, see the package's
docs/EVIDENCE.md). DAD is not added: the package scored DAD on its own stream windows, which do
not map onto the 39 release_v2 DAD clips.

python eating_pkg_eval.py -> out/eating_pkg.json
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

sys.path.insert(0, "D:/rtdms-data/fair_eval/eating_src/models/eating/src")
from rtdms_eating.inference.temporal_filter import FilterParams, TemporalFilter  # noqa: E402

RUNS = Path("C:/Users/youss/projects/RTDMS/models/eating/runs")
MODELS = {
    "Eating pkg v2 (frame + GRU), before": (RUNS / "final_test/probs.csv", 0.6, 0.7),
    "Eating pkg v3 (product)": (RUNS / "mnv3_v3/streams_test/probs.csv", 0.6, 0.7),
    "Eating pkg v6 (mirror NIR)": (RUNS / "mnv3_v6/streams_test/probs.csv", 0.7, 0.9),
}


def load(path):
    by = defaultdict(list)
    with open(path, encoding="utf8") as f:
        for r in csv.DictReader(f):
            if r["source"] != "syndd":
                continue
            p = (r["p_NORMAL"], r["p_EATING"], r["p_DRINKING"])
            by[Path(r["video"].replace("\\", "/")).stem].append(
                (float(r["t_s"]), None if "" in p else tuple(min(1.0, max(0.0, float(x))) for x in p)))
    return {k: sorted(v) for k, v in by.items()}


def intervals(series, drink, eat, enabled):
    f = TemporalFilter(FilterParams(ema_tau_s=0.3, enter={"EATING": eat, "DRINKING": drink},
                                    exit={"EATING": 0.35, "DRINKING": 0.35}, min_on_s=0.4,
                                    min_off_s=0.8, switch_min_s=0.8, stale_s=0.5, reset_gap_s=2.0,
                                    warmup_s=0.3, uncertain_max_p=0.45,
                                    enabled_activities=enabled))
    out = {"DRINKING": [], "EATING": []}
    cur, since = None, None
    last = None
    for t, p in series:
        if last is not None and t <= last:
            continue
        last = t
        st = f.update(t, p).state
        st = st if st in out else None
        if st != cur:
            if cur:
                out[cur].append((since, t))
            cur, since = st, t
    if cur:
        out[cur].append((since, last))
    return out


CLS = ["NORMAL", "EATING", "DRINKING"]


def frame_confusion():
    """3x3 frame confusion (argmax, no filter) on the labelled TEST frames each run saved, per source.
    Same test frames for every version (SynDD 10 test drivers, DAD 3 drivers, EatSense test)."""
    out = {}
    for name, (path, _, _) in MODELS.items():
        if not path.exists():
            continue
        mats = defaultdict(lambda: [[0] * 3 for _ in range(3)])
        with open(path, encoding="utf8") as f:
            for r in csv.DictReader(f):
                if r["label"] not in CLS or "" in (r["p_NORMAL"], r["p_EATING"], r["p_DRINKING"]):
                    continue
                p = [float(r["p_NORMAL"]), float(r["p_EATING"]), float(r["p_DRINKING"])]
                mats[r["source"]][CLS.index(r["label"])][p.index(max(p))] += 1
        res = {}
        for src, m in mats.items():
            n = sum(map(sum, m))
            per = {}
            for i, c in enumerate(CLS):
                tp = m[i][i]
                fp = sum(m[j][i] for j in range(3)) - tp
                fn = sum(m[i]) - tp
                if not sum(m[i]):
                    continue
                pr = tp / (tp + fp) if tp + fp else 0.0
                rc = tp / (tp + fn)
                per[c] = dict(support=sum(m[i]), TP=tp, FP=fp, FN=fn, precision=round(pr, 3),
                              recall=round(rc, 3), F1=round(2 * pr * rc / (pr + rc), 3) if pr + rc else 0.0)
            res[src] = dict(frames=n, accuracy=round(sum(m[i][i] for i in range(3)) / n, 3),
                            macro_F1=round(sum(v["F1"] for v in per.values()) / len(per), 3),
                            classes=CLS, matrix=m, per_class=per)
        out[name] = res
    return out


def main():
    clips = C.syndd_clips("test")
    stems = {c["stem"] for c in clips}
    res = {"clips": len(clips), "tables": {"drinking | SynDD test (276 clips)": [],
                                           "eating | SynDD test (276 clips)": []}}
    for name, (path, d_thr, e_thr) in MODELS.items():
        if not path.exists():
            for t in res["tables"].values():
                t.append(dict(model=name, result="NOT FOUND", why=str(path)))
            continue
        series = load(path)
        miss = stems - set(series)
        drink_only = {s: intervals(v, d_thr, e_thr, ("DRINKING",)) for s, v in series.items()}
        both = {s: intervals(v, d_thr, e_thr, ("EATING", "DRINKING")) for s, v in series.items()}
        for key, beh, ev, thr in (("drinking | SynDD test (276 clips)", "drinking", drink_only, d_thr),
                                  ("eating | SynDD test (276 clips)", "eating", both, e_thr)):
            alert = beh.upper()
            r = C.score(clips, lambda c, ev=ev, alert=alert: ev.get(c["stem"], {}).get(alert, [])
                        if c["stem"] in ev else None, {beh})
            res["tables"][key].append(dict(model=name, threshold=thr,
                                           threshold_source="frozen on validation (package EVIDENCE.md)",
                                           videos_missing=sorted(miss), **r))
    res["frame_confusion_test"] = frame_confusion()
    C.OUT.mkdir(parents=True, exist_ok=True)
    (C.OUT / "eating_pkg.json").write_text(json.dumps(res, indent=1))
    for k, rows in res["tables"].items():
        print("==", k)
        for r in rows:
            print(f"  {r['model']:40s} TP {r.get('TP')} FP {r.get('FP')} FN {r.get('FN')} TN {r.get('TN')} "
                  f"R {r.get('recall')} P {r.get('precision')} F1 {r.get('F1')} FA/h {r.get('false_alarms_per_h')}")


if __name__ == "__main__":
    main()
