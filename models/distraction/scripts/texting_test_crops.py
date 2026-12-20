#!/usr/bin/env python3
"""Texting v3: score the exported phone-in-hand model on a held-out crop folder.

    # build the test drivers on their own (never trained on), all into val/
    python scripts/texting_build_dataset.py --images D:/datasets/mendeley/dataset/Data ... \\
        --only-subjects $test --val-subjects $test --out data/texting_hands/mendeley_test
    python scripts/texting_test_crops.py data/texting_hands/mendeley_test \\
        --save-errors runs/texting/errors

Runs the exported model through the same loader as the Pi (texting.PhoneInHand: NCNN, or ONNX
via OpenCV), so it also checks the export. Reports, per source label, how many crops are called
phone at the config's p_phone, then precision / recall / accuracy over all crops and a short
threshold table. Several folders are scored together. --save-errors copies each wrong crop
to <dir>/<fp|fn>_<label>/ to look at. This is the hand-crop classifier only; the alert-level
test (with look-down and the time window) is texting_eval.py on videos.
"""

from __future__ import annotations

import argparse
import csv
import shutil
import sys
from collections import defaultdict
from pathlib import Path

import cv2

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_distraction.texting import PhoneInHand, load_texting_config  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("data", nargs="+", help="crop folder(s) from texting_build_dataset.py")
    p.add_argument("--split", default="val", help="train / val (default val)")
    p.add_argument("--model", help="override the model path from the config")
    p.add_argument("--texting-config")
    p.add_argument("--save-errors", help="copy wrong crops (at p_phone) into this folder")
    return p.parse_args(argv)


def metrics(rows: list[tuple[str, str, float]], th: float) -> dict:
    tp = sum(c == "phone" and p >= th for c, _, p in rows)
    fp = sum(c == "no_phone" and p >= th for c, _, p in rows)
    fn = sum(c == "phone" and p < th for c, _, p in rows)
    tn = sum(c == "no_phone" and p < th for c, _, p in rows)
    n = tp + fp + fn + tn
    return {"tp": tp, "fp": fp, "fn": fn, "tn": tn,
            "precision": tp / (tp + fp) if tp + fp else None,
            "recall": tp / (tp + fn) if tp + fn else None,
            "accuracy": (tp + tn) / n if n else None}


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_texting_config(args.texting_config)
    model = PhoneInHand(args.model or cfg.model, 4)
    rows, paths = [], []
    for root in map(Path, args.data):
        labels = {}
        man = root / "manifest.csv"
        if man.is_file():
            with open(man, encoding="utf8", newline="") as f:
                labels = {r["file"]: r["label"] for r in csv.DictReader(f)}
        for cls in ("phone", "no_phone"):
            for f in sorted((root / args.split / cls).glob("*.png")):
                img = cv2.imread(str(f), cv2.IMREAD_GRAYSCALE)
                if img is not None:
                    rows.append((cls, labels.get(f.name, "?"), model(img)))
                    paths.append(f)
    if not rows:
        print(f"no crops in {args.split}/ of {args.data}")
        return 1

    print(f"{len(rows)} crops; phone threshold p_phone = {cfg.p_phone}")
    by = defaultdict(list)
    for c, lab, p in rows:
        by[(c, lab)].append(p)
    print("crops called phone, by label:")
    for (c, lab), ps in sorted(by.items()):
        hit = sum(p >= cfg.p_phone for p in ps)
        print(f"  {c:9s} {lab:24s} {hit:5d} / {len(ps):5d}  ({hit / len(ps):.0%})")
    m = metrics(rows, cfg.p_phone)
    fmt = lambda v: "-" if v is None else f"{v:.1%}"  # noqa: E731
    print(f"at {cfg.p_phone}: precision {fmt(m['precision'])}  recall {fmt(m['recall'])}  "
          f"accuracy {fmt(m['accuracy'])}  (tp {m['tp']} fp {m['fp']} fn {m['fn']} tn {m['tn']})")
    print("threshold  precision  recall")
    for th in (0.3, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9):
        t = metrics(rows, th)
        print(f"  {th:.1f}      {fmt(t['precision']):>8s}  {fmt(t['recall']):>7s}")
    if args.save_errors:
        out = Path(args.save_errors)
        n = 0
        for (c, lab, p), f in zip(rows, paths, strict=True):
            if (c == "phone") != (p >= cfg.p_phone):
                d = out / f"{'fn' if c == 'phone' else 'fp'}_{lab}"
                d.mkdir(parents=True, exist_ok=True)
                shutil.copy2(f, d / f"{p:.2f}_{f.name}")
                n += 1
        print(f"{n} wrong crops copied to {out} (file name starts with P(phone))")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
