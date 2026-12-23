"""Whole-driver-region held-phone classifier, leave-subjects-out 6-fold CV (Drive&Act labels-v1).

Fine-tunes YOLO26n-cls (local weights) on grayscale driver region (x >= 30% width, full height),
binary held_phone vs not (or --classes 3). Out-of-fold scores pooled, metrics from
texting_label_eval (same code as the baseline). No flip. Early stopping on an inner split of the
*train* subjects only.

  python scripts/texting_held_cv.py --size 224 [--classes 2] [--epochs 30] [--out DIR]
"""
from __future__ import annotations

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
from texting_label_eval import LABELS, evaluate
from texting_label_propose import DRIVER_X0, ROOT

WEIGHTS = Path("D:/rtdms-data/action_v1/src/yolo26n-cls.pt")
OUT = LABELS / "cv-v1"
CLASSES = ("held_phone", "lookalike_held", "no_phone")
SIZES = (224, 160)


def read_labels(labels=LABELS):
    with (labels / "labels.csv").open(newline="") as f:
        return [r for r in csv.DictReader(f) if r["label"] in CLASSES]


def make_folds(subjects, n_folds=6):
    """Sorted subject ids, 2 per fold (fold k = sorted[2k:2k+2]); disjoint, covers all."""
    subs = sorted(set(subjects), key=lambda v: (len(v), v))
    per = len(subs) // n_folds
    return [subs[i * per:(i + 1) * per] if i < n_folds - 1 else subs[i * per:]
            for i in range(n_folds)]


def inner_split(train_subjects, fold):
    """Hold out 2 train subjects (deterministic by fold) for early stopping."""
    subs = sorted(train_subjects, key=lambda v: (len(v), v))
    k = fold % (len(subs) // 2)
    return [s for i, s in enumerate(subs) if i not in (k, k + len(subs) // 2)], \
        [subs[k], subs[k + len(subs) // 2]]


def build_cache(rows, path):
    """Read driver-region grays from the original videos once; store at each size."""
    import cv2
    if path.exists():
        z = np.load(path)
        return {s: z[f"s{s}"] for s in SIZES}
    man = {r["id"]: r for r in csv.DictReader((LABELS / "manifest.csv").open(newline=""))}
    caps, out = {}, {s: [] for s in SIZES}
    for r in rows:
        m = man[r["id"]]
        cap = caps.setdefault(m["video"], cv2.VideoCapture(str(ROOT / m["video"])))
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(m["frame"]))
        ok, fr = cap.read()
        if not ok:
            raise RuntimeError(f"cannot read {m['video']}@{m['frame']}")
        g = cv2.cvtColor(fr, cv2.COLOR_BGR2GRAY)
        g = g[:, int(DRIVER_X0 * g.shape[1]):]
        for s in SIZES:  # slightly larger than s so a random crop is possible
            out[s].append(cv2.resize(g, (s, s), interpolation=cv2.INTER_AREA))
    path.parent.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(path, **{f"s{s}": np.stack(v) for s, v in out.items()})
    return {s: np.stack(v) for s, v in out.items()}


def augment(x, gen):
    """x: (B,1,H,W) float 0-1. Brightness/contrast, light blur, small crop+resize. No flip."""
    import torch
    import torch.nn.functional as F
    b, _, h, w = x.shape
    c = 1 + (torch.rand(b, 1, 1, 1, generator=gen) - 0.5) * 0.5
    br = (torch.rand(b, 1, 1, 1, generator=gen) - 0.5) * 0.3
    x = ((x - 0.5) * c + 0.5 + br).clamp(0, 1)
    out = []
    for i in range(b):
        s = 1 - 0.1 * float(torch.rand(1, generator=gen))  # crop 90-100 %
        ch, cw = int(h * s), int(w * s)
        y0 = int(torch.randint(0, h - ch + 1, (1,), generator=gen))
        x0 = int(torch.randint(0, w - cw + 1, (1,), generator=gen))
        out.append(F.interpolate(x[i:i + 1, :, y0:y0 + ch, x0:x0 + cw], size=(h, w),
                                 mode="bilinear", align_corners=False))
    x = torch.cat(out)
    if float(torch.rand(1, generator=gen)) < 0.3:
        x = F.avg_pool2d(F.pad(x, (1, 1, 1, 1), mode="replicate"), 3, 1)
    return x


def load_model(n_classes):
    import torch

    from ultralytics import YOLO
    net = YOLO(str(WEIGHTS)).model
    head = net.model[-1]
    head.linear = torch.nn.Linear(head.linear.in_features, n_classes)
    return net


def predict(net, imgs, device, bs=64):
    import torch
    net.eval()
    out = []
    with torch.no_grad():
        for i in range(0, len(imgs), bs):
            x = torch.from_numpy(imgs[i:i + bs]).float().div(255)[:, None].to(device)
            o = net(x.expand(-1, 3, -1, -1))
            out.append((o[0] if isinstance(o, tuple) else o.softmax(1)).cpu().numpy())
    return np.concatenate(out)


def train_fold(imgs, y, tr, va, n_classes, epochs, device, seed):
    import copy

    import torch
    torch.manual_seed(seed)
    gen = torch.Generator().manual_seed(seed)
    net = load_model(n_classes).to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=1e-3, weight_decay=1e-4)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, epochs)
    cnt = np.bincount(y[tr], minlength=n_classes)
    wt = torch.tensor(cnt.sum() / (n_classes * np.maximum(cnt, 1)), dtype=torch.float32,
                      device=device)
    best, best_state, bad = 1e9, None, 0
    for _ in range(epochs):
        net.train()
        seed_e = int(torch.randint(1 << 30, (1,), generator=gen))
        perm = np.random.default_rng(seed_e).permutation(tr)
        for i in range(0, len(perm), 32):
            idx = perm[i:i + 32]
            x = augment(torch.from_numpy(imgs[idx]).float().div(255)[:, None], gen).to(device)
            loss = torch.nn.functional.cross_entropy(
                net(x.expand(-1, 3, -1, -1)), torch.from_numpy(y[idx]).to(device), weight=wt)
            opt.zero_grad()
            loss.backward()
            opt.step()
        sched.step()
        p = predict(net, imgs[va], device)
        vloss = float(-np.log(np.clip(p[np.arange(len(va)), y[va]], 1e-7, 1)).mean())
        if vloss < best - 1e-4:
            best, bad, best_state = vloss, 0, copy.deepcopy(net.state_dict())
        else:
            bad += 1
            if bad >= 6:
                break
    net.load_state_dict(best_state)
    return net


def summarize(oof, folds):
    ev = {name: evaluate(oof, "score", neg) for name, neg in
          (("all_negatives", {"lookalike_held", "no_phone"}),
           ("lookalike_only", {"lookalike_held"}))}
    s = ev["all_negatives"]
    worst = sorted(s["per_subject"].items(), key=lambda kv: kv[1]["recall@10%fpr"])[:3]
    return {"folds": folds, "eval": ev, "worst_subjects": dict(worst)}


def main():
    import torch
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=224, choices=SIZES)
    ap.add_argument("--classes", type=int, default=2, choices=(2, 3))
    ap.add_argument("--epochs", type=int, default=30)
    ap.add_argument("--out", type=Path, default=None)
    a = ap.parse_args()
    out = a.out or (OUT if (a.size, a.classes) == (224, 2) else OUT / f"s{a.size}_c{a.classes}")
    out.mkdir(parents=True, exist_ok=True)
    torch.set_num_threads(4)
    device = "cuda" if torch.cuda.is_available() else "cpu"
    rows = read_labels()
    imgs = build_cache(rows, OUT / "cache_driver_region.npz")[a.size]
    subj = np.array([r["subject"] for r in rows])
    y = np.array([0 if r["label"] == "held_phone" else (1 if a.classes == 2 else CLASSES.index(
        r["label"])) for r in rows])
    if a.classes == 3:
        pass
    folds = make_folds(subj.tolist())
    t0, oof = time.time(), []
    for k, test_s in enumerate(folds):
        te = np.where(np.isin(subj, test_s))[0]
        tr_s, va_s = inner_split([s for s in set(subj) if s not in test_s], k)
        tr, va = np.where(np.isin(subj, tr_s))[0], np.where(np.isin(subj, va_s))[0]
        net = train_fold(imgs, y, tr, va, a.classes, a.epochs, device, k)
        p = predict(net, imgs[te], device)[:, 0]  # p(held_phone)
        for i, s in zip(te, p, strict=True):
            oof.append({"id": rows[i]["id"], "subject": rows[i]["subject"],
                        "label": rows[i]["label"], "score": float(s), "fold": k})
        if k == 0:
            torch.save(net.state_dict(), out / "fold0.pt")
            from texting_held_cv_export import export_fold0
            fold0 = export_fold0(net, a.size, out / "fold0.onnx")
        print(f"fold {k} {test_s} {time.time() - t0:.0f}s", flush=True)
    with (out / "oof.csv").open("w", newline="") as f:
        w = csv.DictWriter(f, ["id", "subject", "label", "score", "fold"])
        w.writeheader()
        w.writerows(oof)
    res = summarize(oof, folds)
    res.update(fold0, weights=str(WEIGHTS), size=a.size, classes=a.classes,
               train_seconds=time.time() - t0, device=device, epochs_max=a.epochs)
    (out / "summary.json").write_text(json.dumps(res, indent=1))
    e = res["eval"]
    keys = ("auc", "auc_ci95", "recall@5%fpr", "recall@10%fpr")
    print(json.dumps({k: {m: e[k][m] for m in keys}
                      for k in e}, indent=1))


if __name__ == "__main__":
    main()
