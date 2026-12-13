"""Part 2B, per image: ONE frozen image set = the SynDD-test rows of action_v1/data/v2/syndd.csv
(10 test drivers, 2.5 fps sampled frames inside the 276 clips). Each row is one moment t of one
video; every model is scored at that same moment:

  full-frame models   nearest frame of the 10 fps frame pass (|dt| <= 0.05 s), same driver view:
                      det_v2d, det_v2h, stock YOLO26n COCO (max box conf of the class, 0 if none),
                      State Farm (P(c1..c4) phone, P(c6) drinking)
  crop models         the row's own crops (crops_pass.py): Action v2 classifier
                      (P(call)+P(texting); P(drinking)), ear phone check (max of two ears),
                      lap phone check
  hand-at-mouth models  held_food3 P(cup) at the nearest pose sample (|dt| <= 0.15 s), IR-4 P(cup)
                      at the nearest saved prediction frame (|dt| <= 0.1 s); 0 when the hand is
                      not at the mouth (the model is not run there on the Pi either)

Labels: phone = clip class call or texting; drink = clip class drinking; every other row is a
negative. Threshold per model = max F1 on the SynDD-val rows (same construction), never test.

python part2_images.py -> out/part2_images.json
"""
from __future__ import annotations

import bisect
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402
import score_part2 as S  # noqa: E402

GRID = np.round(np.arange(0.01, 1.0, 0.01), 2)
BOX_MODELS = {"det_v2d", "det_v2h", "coco"}


def nearest(ts, t, tol):
    k = bisect.bisect_left(ts, t)
    best = None
    for j in (k - 1, k):
        if 0 <= j < len(ts) and abs(ts[j] - t) <= tol and (best is None or abs(ts[j] - t) < abs(ts[best] - t)):
            best = j
    return best


def det_max(z, model, t, names):
    d = z[f"det_{model}"]
    sel = d[(np.abs(d[:, 0] - t) < 1e-3) & np.isin(d[:, 1], names)]
    return float(sel[:, 2].max()) if len(sel) else 0.0


def ir4_frames():
    out = {}
    for p in sorted((C.HELD_OBJ / "ir/camsim_light/predictions").glob("syndd_*.json")):
        d = json.loads(p.read_text())
        fr = d["frames"]
        out[d["job"]["clip"]] = ([f["t"] for f in fr],
                                 [(f["probs"].get("nano|nano/pt") if f["near"]["nano"] else 0.0) or 0.0
                                  for f in fr])
    return out


def scores(split, ir4):
    rows = C.rows_v2("syndd", split)
    cz = S.crops("syndd", split)
    assert len(cz["clip"]) == len(rows)
    from hybrid_alerts import CLASSES
    ic, it, idr = CLASSES.index("call"), CLASSES.index("texting"), CLASSES.index("drinking")
    keys = ["det_v2d", "det_v2h", "coco", "state_farm", "action_v2", "ear_check", "lap_check",
            "held_food3", "ir4"]
    out = {"phone": {k: [] for k in keys}, "drink": {k: [] for k in keys}, "y_phone": [], "y_drink": [],
           "skipped": 0}
    for i, r in enumerate(rows):
        stem = r["clip"].rsplit("_", 1)[0]
        z = S.frame(stem)
        t = float(r["t"])
        j = nearest(list(z["t"]), t, 0.051)
        if j is None:
            out["skipped"] += 1
            continue
        tf = float(z["t"][j])
        out["y_phone"].append(r["cls"] in ("call", "texting"))
        out["y_drink"].append(r["cls"] == "drinking")
        ph, dr = out["phone"], out["drink"]
        for m in ("v2d", "v2h"):
            ph[f"det_{m}"].append(det_max(z, m, tf, [0]))
            dr[f"det_{m}"].append(det_max(z, m, tf, [1]))
        ph["coco"].append(det_max(z, "coco", tf, [67]))
        dr["coco"].append(det_max(z, "coco", tf, [39, 40, 41]))
        ph["state_farm"].append(float(z["sf"][j, S.SF_PHONE].sum()))
        dr["state_farm"].append(float(z["sf"][j, 6]))
        a = cz["act"][i]
        ph["action_v2"].append(float(a[ic] + a[it]))
        dr["action_v2"].append(float(a[idr]))
        ears = [x for x in (cz["ear_r"][i], cz["ear_l"][i]) if not np.isnan(x)]
        ph["ear_check"].append(float(max(ears)) if ears else 0.0)
        ph["lap_check"].append(float(cz["lap"][i]) if not np.isnan(cz["lap"][i]) else 0.0)
        k = nearest(list(z["held_t"]), t, 0.151)
        pc = float(z["held_p_cup"][k]) if k is not None and z["held_near"][k] and not np.isnan(z["held_p_cup"][k]) else 0.0
        dr["held_food3"].append(pc)
        f = ir4.get(stem)
        q = 0.0
        if f is not None:
            kk = nearest(f[0], t, 0.101)
            q = float(f[1][kk]) if kk is not None else 0.0
        dr["ir4"].append(q)
    for task in ("phone", "drink"):
        out[task] = {k: np.array(v) for k, v in out[task].items() if v}
    out["y_phone"], out["y_drink"] = np.array(out["y_phone"]), np.array(out["y_drink"])
    return out


def metrics(y, s, thr):
    p = s >= thr
    tp, fp = int((p & y).sum()), int((p & ~y).sum())
    fn, tn = int((~p & y).sum()), int((~p & ~y).sum())
    pr = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else None
    f1 = 2 * pr * rc / (pr + rc) if pr and rc else 0.0
    r3 = lambda x: None if x is None else round(x, 3)  # noqa: E731
    return dict(images=len(y), TP=tp, FP=fp, FN=fn, TN=tn, accuracy=r3((tp + tn) / len(y)),
                precision=r3(pr), recall=r3(rc), F1=r3(f1), false_alarms=fp)


def main():
    ir4 = ir4_frames()
    val, test = scores("val", ir4), scores("test", ir4)
    res = {"frozen_set": dict(images=int(len(test["y_phone"])), skipped_no_frame=test["skipped"],
                              phone_pos=int(test["y_phone"].sum()), drink_pos=int(test["y_drink"].sum())),
           "tables": {}}
    for task, yk in (("phone", "y_phone"), ("drink", "y_drink")):
        rows = [dict(model="never alert", threshold="-", threshold_source="baseline",
                     **metrics(test[yk], np.zeros(len(test[yk])), 0.5))]
        for m in test[task]:
            grid = GRID[GRID >= 0.05] if m in BOX_MODELS else GRID  # boxes cached from conf 0.05
            f1s = [metrics(val[yk], val[task][m], t)["F1"] for t in grid]
            thr = float(grid[int(np.argmax(f1s))])
            rows.append(dict(model=m, threshold=thr, threshold_source="max F1 on SynDD-val rows",
                             val_F1=max(f1s), **metrics(test[yk], test[task][m], thr)))
        res["tables"][task] = rows
    C.OUT.mkdir(parents=True, exist_ok=True)
    (C.OUT / "part2_images.json").write_text(json.dumps(res, indent=1, default=float))
    print(json.dumps(res["frozen_set"]))
    for task, rows in res["tables"].items():
        print("==", task)
        for r in rows:
            print(f"  {r['model']:12s} thr {r['threshold']} TP {r['TP']} FP {r['FP']} FN {r['FN']} "
                  f"TN {r['TN']} P {r['precision']} R {r['recall']} F1 {r['F1']}")


if __name__ == "__main__":
    main()
