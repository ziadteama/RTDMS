"""Combined Drive&Act + SynDD(train drivers) held-phone CV (cv-v2): classifier, detector, rank-avg.

Same recipe as texting_held_cv (YOLO26n-cls, grey 224, binary, no flip, inner early stopping),
6 folds: 2 Drive&Act subjects + ~8 SynDD subjects held out. Also trains SynDD-only and
Drive&Act-only models on the same folds (does mixing help?). SynDD val/test are never opened.

  python scripts/texting_held_cv2.py [--epochs 30] [--modes mixed,syndd,da]
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import texting_held_cv as v1
from texting_label_eval import evaluate, max_score

SY = Path("D:/rtdms-data/texting-ir-clean/labels-v2-syndd")
OUT = SY / "cv-v2"
NEG = {"lookalike_held", "no_phone"}
MODES = ("mixed", "syndd", "da")


# ---- pure parts ---------------------------------------------------------------------------------
def make_folds_v2(da_subjects, sy_subjects, n_folds=6):
    """Fold k -> subject keys ('da:<id>', 'sy:<id>'): contiguous sorted chunks per dataset."""
    out = [[] for _ in range(n_folds)]
    for tag, subs in (("da", sorted(set(da_subjects), key=lambda v: (len(v), v))),
                      ("sy", sorted(set(sy_subjects)))):
        for k, chunk in enumerate(np.array_split(np.array(subs, dtype=object), n_folds)):
            out[k] += [f"{tag}:{s}" for s in chunk]
    return out


def inner_split_v2(train_keys, fold):
    """Hold out ~1/8 of train subjects per dataset (deterministic by fold) for early stopping."""
    val = []
    for tag in ("da", "sy"):
        subs = sorted((k for k in train_keys if k.startswith(tag)), key=lambda v: (len(v), v))
        if not subs:
            continue
        n = max(2, len(subs) // 8)
        val += [subs[(fold + i * len(subs) // n) % len(subs)] for i in range(n)]
    return [k for k in train_keys if k not in val], val


def rank01(x):
    """Average ranks (ties averaged) scaled to (0, 1]."""
    x = np.asarray(x, float)
    order = np.argsort(x, kind="stable")
    r = np.empty(len(x))
    r[order] = np.arange(1, len(x) + 1)
    for v in np.unique(x):
        m = x == v
        r[m] = r[m].mean()
    return r / len(x)


# ---- data ---------------------------------------------------------------------------------------
def load_da():
    rows = v1.read_labels()
    imgs = v1.build_cache(rows, v1.OUT / "cache_driver_region.npz")[224]
    det = {r["id"]: float(r["det_noconsole"]) for r in
           csv.DictReader((v1.LABELS / "eval" / "scores.csv").open(newline=""))}
    return [dict(id="da" + r["id"], dataset="da", subject=f"da:{r['subject']}", label=r["label"],
                 det=det[r["id"]]) for r in rows], imgs


def load_syndd(out):
    """SynDD train frames: grey 224 of the driver crop + detector score (no console zone)."""
    import cv2
    from texting_label_syndd import SOURCE, CropCap
    cache, det_csv = out / "syndd_cache.npz", out / "syndd_det.csv"
    with (SY / "labels.csv").open(newline="") as f:
        lab = [r for r in csv.DictReader(f) if r["label"] != "unclear"]
    man = {r["id"]: r for r in csv.DictReader((SY / "manifest.csv").open(newline=""))}
    rows = [dict(id="sy" + r["id"], dataset="sy", subject=f"sy:{r['subject']}", label=r["label"],
                 video=man[r["id"]]["video"], frame=int(man[r["id"]]["frame"])) for r in lab]
    if cache.exists() and det_csv.exists():
        dets = {r["id"]: float(r["det"]) for r in csv.DictReader(det_csv.open(newline=""))}
        for r in rows:
            r["det"] = dets[r["id"]]
        return rows, np.load(cache)["imgs"]
    from texting_label_propose import make_detector
    det = make_detector(Path("models/det_v2d_ir_512.onnx").resolve())
    caps, imgs = {}, [None] * len(rows)
    for i in sorted(range(len(rows)), key=lambda i: (rows[i]["video"], rows[i]["frame"])):
        r = rows[i]
        cap = caps.setdefault(r["video"], CropCap(SOURCE / r["video"]))
        cap.set(cv2.CAP_PROP_POS_FRAMES, r["frame"])
        ok, fr = cap.read()
        if not ok:
            raise RuntimeError(f"cannot read {r['video']}@{r['frame']}")
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        imgs[i] = cv2.resize(g, (224, 224), interpolation=cv2.INTER_AREA)
        dets = [((d.box.x1, d.box.y1, d.box.x2, d.box.y2), float(d.conf))
                for d in det.detect(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR))
                if d.cls == "phone" and d.conf >= 0.05]
        r["det"] = max_score(dets)  # no console zone for SynDD
    imgs = np.stack(imgs)
    np.savez_compressed(cache, imgs=imgs)
    with det_csv.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["id", "subject", "label", "det", "console_zone"])
        w.writerows([r["id"], r["subject"], r["label"], r["det"], "none"] for r in rows)
    return rows, imgs


# ---- CV -----------------------------------------------------------------------------------------
def run_mode(mode, rows, imgs, y, folds, epochs, device, out):
    subj = np.array([r["subject"] for r in rows])
    ds = np.array([r["dataset"] for r in rows])
    allowed = {"mixed": ("da", "sy"), "syndd": ("sy",), "da": ("da",)}[mode]
    pred, nets, t0 = np.full(len(rows), np.nan), {}, time.time()
    for k, test_k in enumerate(folds):
        tr_keys = [s for s in sorted(set(subj[np.isin(ds, allowed)])) if s not in test_k]
        fit_k, va_k = inner_split_v2(tr_keys, k)
        tr, va = np.where(np.isin(subj, fit_k))[0], np.where(np.isin(subj, va_k))[0]
        net = v1.train_fold(imgs, y, tr, va, 2, epochs, device, k)
        te = np.where(np.isin(subj, test_k))[0]
        pred[te] = v1.predict(net, imgs[te], device)[:, 0]
        if k == 0 and mode == "mixed":
            nets[0] = net
        print(f"{mode} fold {k} {time.time() - t0:.0f}s", flush=True)
    return pred, nets.get(0), time.time() - t0


def metrics(rows, score_key, sub):
    rs = [r for r in rows if sub is None or r["dataset"] == sub]
    e = evaluate(rs, score_key, NEG)
    return {"auc": e["auc"], "ci95": e["auc_ci95"], "r@5": e["recall@5%fpr"],
            "r@10": e["recall@10%fpr"], "n_pos": e["n_pos"], "n_neg": e["n_neg"],
            "per_subject": e["per_subject"]}


def add_rank_avg(rows, cls_key, name):
    for d in ("da", "sy"):
        idx = [i for i, r in enumerate(rows) if r["dataset"] == d]
        c = rank01([rows[i][cls_key] for i in idx])
        dt = rank01([rows[i]["det"] for i in idx])
        for j, i in enumerate(idx):
            rows[i][name] = (c[j] + dt[j]) / 2


def worst(m, n=3):
    ps = [(k, v["auc"]) for k, v in m["per_subject"].items() if v["auc"] == v["auc"]]
    return sorted(ps, key=lambda kv: kv[1])[:n]


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--modes", default=",".join(MODES))
    ap.add_argument("--out", type=Path, default=OUT)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    da_rows, da_imgs = load_da()
    sy_rows, sy_imgs = load_syndd(out)
    rows, imgs = da_rows + sy_rows, np.concatenate([da_imgs, sy_imgs])
    y = np.array([0 if r["label"] == "held_phone" else 1 for r in rows])
    folds = make_folds_v2([r["subject"][3:] for r in da_rows],
                          [r["subject"][3:] for r in sy_rows])
    fold_of = {s: k for k, f in enumerate(folds) for s in f}
    for r in rows:
        r["fold"] = fold_of[r["subject"]]
    res = {"folds": folds, "console_zone": {"da": "excluded (det_noconsole)", "sy": "none exists"},
           "epochs_max": a.epochs, "device": device, "train_seconds": {}, "modes": {}}
    for mode in a.modes.split(","):
        pred, net0, secs = run_mode(mode, rows, imgs, y, folds, a.epochs, device, out)
        key = "cls" if mode == "mixed" else f"cls_{mode}"
        for r, p in zip(rows, pred, strict=True):
            r[key] = float(p)
        res["train_seconds"][mode] = secs
        if net0 is not None:
            from texting_held_cv_export import export_fold0
            res["fold0_onnx"] = export_fold0(net0, 224, out / "fold0.onnx")
    scored = [k for k in ("cls", "cls_syndd", "cls_da") if k in rows[0]]
    for k in scored:
        add_rank_avg(rows, k, "avg" if k == "cls" else "avg_" + k[4:])
    for sub, nm in ((None, "all"), ("da", "driveact"), ("sy", "syndd")):
        res["modes"][nm] = {k: metrics(rows, k, sub) for k in
                            ["det", *scored, *(s for s in rows[0] if s.startswith("avg"))]}
    res["worst_subjects_by_auc"] = {nm: {k: worst(v) for k, v in res["modes"][nm].items()}
                                    for nm in ("driveact", "syndd")}
    cols = ["id", "dataset", "subject", "label", "cls", "det", "fold"] + [
        k for k in rows[0] if k.startswith(("cls_", "avg"))]
    with (out / "oof.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)
    (out / "summary.json").write_text(json.dumps(res, indent=1))
    for nm, d in res["modes"].items():
        for k, m in d.items():
            print(nm, k, f"{m['auc']:.3f}", [round(c, 3) for c in m["ci95"] or []],
                  f"{m['r@5']:.2f} {m['r@10']:.2f}")
    print(json.dumps({k: res[k] for k in ("train_seconds", "fold0_onnx") if k in res}))


if __name__ == "__main__":
    main()
