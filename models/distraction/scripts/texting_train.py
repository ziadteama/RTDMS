#!/usr/bin/env python3
"""Texting v3, step 2: train the phone-in-hand classifier and export it for the Pi.
TRAINING ENV ONLY (pip install -e ".[train]"; a GPU helps but a 128 px nano classifier also
trains on a laptop CPU in well under an hour for a few thousand crops).

    python scripts/texting_train.py data/texting_hands
    python scripts/texting_train.py data/texting_hands --epochs 80 --out models/texting_v3b

Input: the folder from texting_build_dataset.py (train/ val/ with phone/ no_phone/).
Model: YOLO26n-cls at 128 px (the crop size). Augmentation suits IR hand crops: no hue /
saturation (gray), brightness, rotation, shift, scale, horizontal flip (left / right hand),
random erasing (fingers over the phone). Output: <out>/ (NCNN: model.ncnn.param / .bin /
metadata.yaml) + <out>/model.onnx + classes.json, which configs/texting.yaml's `model` points at.
Prints val accuracy and the phone / no_phone confusion so a bad dataset shows up here, before
the alert-level evaluation (texting_eval.py).
"""

from __future__ import annotations

import argparse
import json
import shutil
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("data", help="dataset folder with train/ and val/")
    p.add_argument("--model", default="yolo26n-cls.pt")
    p.add_argument("--imgsz", type=int, default=128)
    p.add_argument("--epochs", type=int, default=60)
    p.add_argument("--batch", type=int, default=128)
    p.add_argument("--device", default=None, help="e.g. 0 or cpu (default: Ultralytics picks)")
    p.add_argument("--name", default="texting_v3")
    p.add_argument("--out", default="models/texting_v3")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    from ultralytics import YOLO

    data = Path(args.data).resolve()
    for split in ("train", "val"):
        for cls in ("phone", "no_phone"):
            if not any((data / split / cls).glob("*.png")):
                raise SystemExit(f"{data / split / cls} is empty: build the dataset first")
    model = YOLO(args.model)
    model.train(data=str(data), imgsz=args.imgsz, epochs=args.epochs, batch=args.batch,
                device=args.device, project=str(ROOT / "runs" / "texting"), name=args.name,
                exist_ok=True, patience=15, seed=0, deterministic=True,
                hsv_h=0.0, hsv_s=0.0, hsv_v=0.4, degrees=20.0, translate=0.15, scale=0.3,
                fliplr=0.5, erasing=0.25)
    best = Path(model.trainer.best)
    trained = YOLO(str(best))
    m = trained.val(data=str(data), imgsz=args.imgsz, split="val", plots=False)
    names = trained.names
    print(f"val top-1 accuracy {m.top1:.3f}")
    cm = getattr(m, "confusion_matrix", None)
    if cm is not None:
        print("confusion (rows = predicted, cols = true):", [names[i] for i in range(len(names))])
        print(cm.matrix.astype(int))

    out = (ROOT / args.out).resolve()
    out.mkdir(parents=True, exist_ok=True)
    ncnn_dir = Path(trained.export(format="ncnn", imgsz=args.imgsz))
    for f in ("model.ncnn.param", "model.ncnn.bin", "metadata.yaml"):
        shutil.copy2(ncnn_dir / f, out / f)
    onnx = Path(YOLO(str(best)).export(format="onnx", imgsz=args.imgsz, simplify=True,
                                       dynamic=False, opset=12))
    shutil.copy2(onnx, out / "model.onnx")
    (out / "classes.json").write_text(json.dumps([names[i] for i in range(len(names))]))
    print(f"exported to {out} (NCNN + ONNX); set `model:` in configs/texting.yaml if not default")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
