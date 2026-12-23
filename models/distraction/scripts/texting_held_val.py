"""Final held-phone classifier (cv-v2 recipe, all combined labels) scored on blind SynDD val.

Train: Drive&Act labels-v1 + SynDD-train labels-v2 (unclear dropped), YOLO26n-cls grey 224
binary, fixed epochs = median best epoch of the cv-v2 mixed folds (re-measured here: the cv-v2
summary did not store them), seed 0. Score the 600 val frames (labels-v3-syndd-val): classifier,
detector det_v2d (max phone >= 0.05 on the driver crop), tie-averaged rank average.
SynDD test is never opened.

  python scripts/texting_held_val.py [--out D:/.../labels-v3-syndd-val/eval]
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
import texting_held_cv as v1
import texting_held_cv2 as v2
from texting_label_eval import DEFAULT_THRESHOLD, evaluate, max_score, recall_at, threshold_at_fpr

VAL = Path("D:/rtdms-data/texting-ir-clean/labels-v3-syndd-val")
NEG_VAL = {"no_phone", "lookalike_held", "resting_phone"}  # unclear dropped, held_phone positive
CALL, TEXTING = ("class2", "class3"), ("class5", "class6")
SCORES = ("cls", "det", "rank")


# ---- pure parts ---------------------------------------------------------------------------------
def split_rows(rows):
    """Evaluated rows: held_phone + NEG_VAL labels (unclear and anything else dropped)."""
    return [r for r in rows if r["label"] == "held_phone" or r["label"] in NEG_VAL]


def add_rank(rows):
    """rank = mean of tie-averaged ranks of cls and det over the evaluated rows."""
    use = split_rows(rows)
    c = v2.rank01([r["cls"] for r in use])
    d = v2.rank01([r["det"] for r in use])
    for r in rows:
        r["rank"] = None
    for r, a, b in zip(use, c, d, strict=True):
        r["rank"] = float((a + b) / 2)


def subtype_recall(rows, score, thr, classes):
    pos = [float(r[score]) for r in rows if r["label"] == "held_phone"
           and r["interval_detail"] in classes]
    return {"n": len(pos), "recall": recall_at(pos, thr)}


def summarize(rows):
    """Metrics per score (AUC + subject-bootstrap CI, recall@5/10 % FPR, call/texting recall)."""
    use = split_rows(rows)
    neg = [r for r in use if r["label"] != "held_phone"]
    out = {"n_pos": sum(r["label"] == "held_phone" for r in use), "n_neg": len(neg),
           "labels": {k: sum(r["label"] == k for r in rows)
                      for k in sorted({r["label"] for r in rows})},
           "scores": {}}
    for s in SCORES:
        e = evaluate(use, s, NEG_VAL)
        t10 = e["thr@10%fpr"]
        m = {k: e[k] for k in ("auc", "auc_ci95", "recall@5%fpr", "recall@10%fpr", "thr@10%fpr")}
        m["call_recall@10%fpr"] = subtype_recall(use, s, t10, CALL)
        m["texting_recall@10%fpr"] = subtype_recall(use, s, t10, TEXTING)
        m["per_driver"] = e["per_subject"]
        look = [r for r in use if r["label"] in ("held_phone", "lookalike_held")]
        n_look = sum(r["label"] == "lookalike_held" for r in look)
        m["lookalike_only"] = {"n_neg": n_look, **(
            {k: v for k, v in evaluate(look, s, {"lookalike_held"}).items()
             if k in ("auc", "auc_ci95")} if n_look >= 10 else {})}
        out["scores"][s] = m
    pos = np.array([r["det"] for r in use if r["label"] == "held_phone"])
    ng = np.array([r["det"] for r in neg])
    out["release_rule_det>=0.40"] = {"recall": float((pos >= DEFAULT_THRESHOLD).mean()),
                                     "fpr": float((ng >= DEFAULT_THRESHOLD).mean()),
                                     "thr": DEFAULT_THRESHOLD}
    out["thr@10%fpr_check"] = threshold_at_fpr(ng, 0.10)
    return out


# ---- training (I/O) -----------------------------------------------------------------------------
def fold_best_epochs(rows, imgs, y, folds, device, max_epochs):
    """Re-run the cv-v2 mixed folds, recording the best epoch of each (train_fold's own rule)."""
    subj = np.array([r["subject"] for r in rows])
    orig, calls, res = v1.predict, [], []
    v1.predict = lambda net, x, dev, bs=64: calls.append(orig(net, x, dev, bs)) or calls[-1]
    try:
        for k, test_k in enumerate(folds):
            keys = [s for s in sorted(set(subj)) if s not in test_k]
            fit_k, va_k = v2.inner_split_v2(keys, k)
            tr, va = np.where(np.isin(subj, fit_k))[0], np.where(np.isin(subj, va_k))[0]
            calls.clear()
            v1.train_fold(imgs, y, tr, va, 2, max_epochs, device, k)
            vl = [float(-np.log(np.clip(p[np.arange(len(va)), y[va]], 1e-7, 1)).mean())
                  for p in calls]
            best, ep = 1e9, 0
            for i, v in enumerate(vl, 1):
                if v < best - 1e-4:
                    best, ep = v, i
            res.append({"fold": k, "best_epoch": ep, "epochs_run": len(vl)})
            print("fold", res[-1], flush=True)
    finally:
        v1.predict = orig
    return res


def train_final(imgs, y, epochs, max_epochs, device, seed=0):
    """All labels, no validation: cosine schedule of the cv-v2 recipe (T_max=max_epochs), stop
    after `epochs` (what an early-stopped fold's best checkpoint corresponds to)."""
    import torch
    torch.manual_seed(seed)
    gen = torch.Generator().manual_seed(seed)
    net = v1.load_model(2).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, max_epochs)
    cnt = np.bincount(y, minlength=2)
    wt = torch.tensor(cnt.sum() / (2 * cnt), dtype=torch.float32, device=device)
    for _ in range(epochs):
        net.train()
        perm = np.random.default_rng(int(torch.randint(1 << 30, (1,), generator=gen))
                                     ).permutation(len(y))
        for i in range(0, len(perm), 32):
            idx = perm[i:i + 32]
            x = v1.augment(torch.from_numpy(imgs[idx]).float().div(255)[:, None], gen).to(device)
            loss = torch.nn.functional.cross_entropy(
                net(x.expand(-1, 3, -1, -1)), torch.from_numpy(y[idx]).to(device), weight=wt)
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
    return net


# ---- val scoring (I/O) --------------------------------------------------------------------------
def score_val(onnx_path):
    """Per val frame: grey 224 crop -> classifier p(held); detector max phone >= 0.05."""
    import cv2
    import onnxruntime as ort
    from texting_label_propose import make_detector
    from texting_label_syndd import SOURCE, CropCap
    with (VAL / "labels.csv").open(newline="") as f:
        rows = list(csv.DictReader(f))
    det = make_detector(Path("models/det_v2d_ir_512.onnx").resolve())
    sess = ort.InferenceSession(str(onnx_path), providers=["CPUExecutionProvider"])
    caps = {}
    for r in sorted(rows, key=lambda r: (r["video"], int(r["frame"]))):
        cap = caps.setdefault(r["video"], CropCap(SOURCE / r["video"]))
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(r["frame"]))
        ok, fr = cap.read()
        if not ok:
            raise RuntimeError(f"cannot read {r['video']}@{r['frame']}")
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        x = cv2.resize(g, (224, 224), interpolation=cv2.INTER_AREA)
        x = x.astype(np.float32)[None, None] / 255
        r["cls"] = float(sess.run(None, {"x": x})[0][0, 0])
        dets = [((d.box.x1, d.box.y1, d.box.x2, d.box.y2), float(d.conf))
                for d in det.detect(cv2.cvtColor(g, cv2.COLOR_GRAY2BGR))
                if d.cls == "phone" and d.conf >= 0.05]
        r["det"] = max_score(dets)
    return rows


def main():
    import torch
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=VAL / "eval")
    ap.add_argument("--max-epochs", type=int, default=30)
    a = ap.parse_args()
    out = a.out
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    da_rows, da_imgs = v2.load_da()
    sy_rows, sy_imgs = v2.load_syndd(v2.OUT)
    rows, imgs = da_rows + sy_rows, np.concatenate([da_imgs, sy_imgs])
    y = np.array([0 if r["label"] == "held_phone" else 1 for r in rows])
    ep_file = out / "fold_epochs.json"
    if ep_file.exists():
        fe = json.loads(ep_file.read_text())
    else:
        folds = v2.make_folds_v2([r["subject"][3:] for r in da_rows],
                                 [r["subject"][3:] for r in sy_rows])
        fe = fold_best_epochs(rows, imgs, y, folds, device, a.max_epochs)
        ep_file.write_text(json.dumps(fe))
    epochs = int(np.median([f["best_epoch"] for f in fe]))
    t0 = time.time()
    net = train_final(imgs, y, epochs, a.max_epochs, device)
    train_s = time.time() - t0
    torch.save(net.state_dict(), out / "final.pt")
    from texting_held_cv_export import export_fold0
    export = export_fold0(net, 224, out / "final.onnx")
    scored = score_val(out / "final.onnx")
    add_rank(scored)
    cols = ["id", "subject", "label", "interval_detail", "cls", "det", "rank"]
    with (out / "scores.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(scored)
    res = summarize(scored)
    res.update(fold_best_epochs=fe, final_epochs=epochs, max_epochs_schedule=a.max_epochs,
               train_seconds=train_s, n_train=len(y), device=device, export=export, seed=0)
    (out / "summary.json").write_text(json.dumps(res, indent=1))
    for s, m in res["scores"].items():
        print(s, f"{m['auc']:.3f}", m["auc_ci95"], m["recall@5%fpr"], m["recall@10%fpr"],
              m["call_recall@10%fpr"], m["texting_recall@10%fpr"])
    print(res["release_rule_det>=0.40"], epochs, train_s)


if __name__ == "__main__":
    main()
