#!/usr/bin/env python3
"""Train the eating mouth model (food / cup / empty) on eating/build_crops.py output, export it
for the Pi (PC only: Ultralytics + torch).

    python eating/train.py D:/rtdms-data/eating/crops
    python eating/train.py D:/rtdms-data/eating/crops --epochs 60 --model yolo26s-cls.pt

YOLO26n-cls at 128 px, gray crops, the drinking work's extra augmentations (action_v1/src/
augment.py CropAug: fisheye / barrel warp, tilt, low light, blur, noise). Writes
models/eating_v1/: eat_mouth.onnx, classes.json, mouth_fit.json (copied from held_v1, for
running without --held), eating_params.json (rule defaults until eval_events.py --sweep).
"""

from __future__ import annotations

import argparse
import json
import shutil
from collections import Counter
from pathlib import Path

import _paths  # noqa: F401

CLASSES = ("food", "cup", "empty")


def check_dataset(root: Path) -> dict[str, Counter]:
    out = {}
    for sp in ("train", "val"):
        c = Counter({k: len(list((root / sp / k).glob("*.jpg"))) for k in CLASSES})
        missing = [k for k in CLASSES if c[k] == 0]
        if missing:
            raise SystemExit(f"{root / sp}: no images for {missing} (all three classes needed; "
                             "see eating/README.md for the negative sources)")
        out[sp] = c
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("crops", type=Path)
    ap.add_argument("--model", default="yolo26n-cls.pt")
    ap.add_argument("--epochs", type=int, default=40)
    ap.add_argument("--batch", type=int, default=128)
    ap.add_argument("--runs", type=Path, default=Path("D:/rtdms-data/eating/runs"))
    ap.add_argument("--name", default="eat_mouth")
    ap.add_argument("--out", type=Path, default=_paths.EATING)
    a = ap.parse_args()

    counts = check_dataset(a.crops)
    for sp, c in counts.items():
        print(sp, dict(c))

    import torchvision.transforms as T
    from augment import CropAug
    from ultralytics import YOLO
    from ultralytics.models.yolo.classify import ClassificationTrainer

    class AugTrainer(ClassificationTrainer):
        def build_dataset(self, img_path, mode="train", batch=None):
            ds = super().build_dataset(img_path, mode, batch)
            if mode == "train":
                ds.torch_transforms = T.Compose([CropAug(), ds.torch_transforms])
            return ds

    model = YOLO(a.model)
    model.train(data=str(a.crops), trainer=AugTrainer, imgsz=128, epochs=a.epochs,
                batch=a.batch, patience=10, project=str(a.runs), name=a.name, exist_ok=True,
                seed=0, fliplr=0.5, scale=0.2, erasing=0.3, auto_augment=None, hsv_h=0, hsv_s=0,
                hsv_v=0, cos_lr=True, lr0=0.001, optimizer="AdamW", warmup_epochs=1, plots=True)
    best = a.runs / a.name / "weights" / "best.pt"
    trained = YOLO(str(best))
    onnx = Path(trained.export(format="onnx", imgsz=128, opset=12, simplify=True))

    a.out.mkdir(parents=True, exist_ok=True)
    shutil.copy(onnx, a.out / "eat_mouth.onnx")
    names = [trained.names[i] for i in sorted(trained.names)]
    (a.out / "classes.json").write_text(json.dumps({"names": names}, indent=1))
    shutil.copy(_paths.HELD / "mouth_fit.json", a.out / "mouth_fit.json")
    params = a.out / "eating_params.json"
    if not params.is_file():
        from rtdms_distraction.eating import EatingParams

        params.write_text(json.dumps({"params": EatingParams().__dict__,
                                      "chosen_on": "defaults (run eval_events.py --sweep)"},
                                     indent=1))
    (a.out / "train_info.json").write_text(json.dumps({
        "weights": str(best), "base": a.model, "epochs": a.epochs, "imgsz": 128,
        "counts": {sp: dict(c) for sp, c in counts.items()}}, indent=1))
    print(f"exported -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
