#!/usr/bin/env python3
"""Mouth-hand crops for the eating model, from extract_frames.py output (PC, not the Pi).

    python eating/build_crops.py D:/rtdms-data/driveact
    python eating/build_crops.py D:/rtdms-data/driveact D:/rtdms-data/syndd   # + SynDD negatives

Each <dataset folder> holds manifest.csv + images/all/ (scripts/extract_frames.py). Per frame:
YOLO26n-pose (Ultralytics, PC only) -> driver wrists; mouth from the pose head points
(mouth_fit.json, as the runtime does without a face mesh); hand within K = 1.25 face heights of
the mouth -> the SAME 128 px crop as the live drinking / eating checks (held_live.grip_crop +
held_runtime.square_cover). Frames with no hand at the mouth are skipped: most Drive&Act
"eating" frames are food handled in the lap, which is not what this model learns.

Classes: eating -> food, drinking -> cup, neg_* (hand on head, yawning, preparing food, ...) ->
empty. Split by driver with eating/split.json (Drive&Act ids); other datasets' drivers go to
train unless listed there.

--extra-crops <folder> adds an existing drinking crop set (train|val / cup_bottle|empty_hand|food,
e.g. the held-object corpus the current drinking model was trained on) as cup / empty, keeping
its own train / val split; its food crops are skipped (mostly no visible food, HELD_OBJECT.md).
This gives the shared model the drinking model's cup data, so it can match it on drinking.

Writes <out>/{train,val,test}/{food,cup,empty}/*.jpg and <out>/crops.csv.
"""

from __future__ import annotations

import argparse
import csv
import json
import shutil
from collections import Counter
from pathlib import Path

import _paths  # noqa: F401
import cv2
import numpy as np
from held_live import grip_crop
from held_runtime import K, pose_mouth, square_cover

CLASS_OF = {"eating": "food", "drinking": "cup"}
EXTRA_OF = {"cup_bottle": "cup", "empty_hand": "empty"}  # held-object corpus folders


def class_of(label: str) -> str | None:
    if label in CLASS_OF:
        return CLASS_OF[label]
    return "empty" if label.startswith("neg_") else None


def split_of(driver: str, split: dict) -> str:
    for name in ("test", "val"):
        if driver in split.get(name, []):
            return name
    return "train"


def driver_kp(result) -> np.ndarray | None:
    """(17, 3) keypoints of the highest-scoring person, or None."""
    kps = result.keypoints
    if kps is None or kps.data is None or len(kps.data) == 0:
        return None
    best = int(result.boxes.conf.argmax()) if result.boxes is not None else 0
    return kps.data[best].cpu().numpy().astype(np.float64)


def crop_for(gray: np.ndarray, kp: np.ndarray | None, fit: dict):
    """(distance in face heights, 128 px crop) or (None, None) when there is no hand / mouth."""
    if kp is None:
        return None, None
    got = pose_mouth(kp, fit)
    if got is None:
        return None, None
    mouth, fh = got
    d, crop = grip_crop(kp, mouth, fh)
    if d is None:
        return None, None
    return d, square_cover(gray, *crop)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("datasets", nargs="*", type=Path, help="folders with manifest.csv + images/all")
    ap.add_argument("--extra-crops", type=Path, action="append", default=[],
                    help="existing crop set: train|val/cup_bottle|empty_hand/*.jpg")
    ap.add_argument("--out", type=Path, default=Path("D:/rtdms-data/eating/crops"))
    ap.add_argument("--pose", default="yolo26n-pose.pt", help="Ultralytics pose weights")
    ap.add_argument("--k", type=float, default=K, help="hand-mouth gate, face heights")
    ap.add_argument("--split", type=Path, default=_paths.SPLIT)
    ap.add_argument("--fit", type=Path, default=_paths.HELD / "mouth_fit.json")
    a = ap.parse_args()

    from ultralytics import YOLO  # training-side only

    pose = YOLO(a.pose)
    fit = json.loads(a.fit.read_text())
    split = json.loads(a.split.read_text())
    rows, counts, seen = [], Counter(), Counter()
    for ds in a.datasets:
        with open(ds / "manifest.csv", newline="", encoding="utf8") as fh:
            items = [r for r in csv.DictReader(fh) if class_of(r["label"])]
        print(f"{ds}: {len(items)} labelled frames", flush=True)
        for i, r in enumerate(items):
            img = cv2.imread(str(ds / "images" / "all" / r["file"]))
            if img is None:
                continue
            cls = class_of(r["label"])
            seen[cls] += 1
            res = pose.predict(img, imgsz=640, conf=0.3, verbose=False)[0]
            d, crop = crop_for(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), driver_kp(res), fit)
            if d is None or d > a.k:
                continue
            sp = split_of(r["driver"], split)
            dest = a.out / sp / cls / r["file"]
            dest.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(dest), crop, [cv2.IMWRITE_JPEG_QUALITY, 95])
            rows.append({"file": r["file"], "split": sp, "class": cls, "driver": r["driver"],
                         "label": r["label"], "d": round(d, 3), "source": r.get("source", "")})
            counts[(sp, cls)] += 1
            if i % 200 == 0:
                print(f"  {i}/{len(items)}", flush=True)
    for ex in a.extra_crops:
        n = Counter()
        for sp in ("train", "val"):
            for folder, cls in EXTRA_OF.items():
                for f in sorted((ex / sp / folder).glob("*.jpg")):
                    dest = a.out / sp / cls / f"extra_{ex.name}_{f.name}"
                    dest.parent.mkdir(parents=True, exist_ok=True)
                    shutil.copy(f, dest)
                    rows.append({"file": dest.name, "split": sp, "class": cls, "driver": "",
                                 "label": folder, "d": "", "source": f"extra:{ex}"})
                    counts[(sp, cls)] += 1
                    n[(sp, cls)] += 1
        if not n:
            raise SystemExit(f"--extra-crops {ex}: no train|val/cup_bottle|empty_hand/*.jpg")
        print(f"{ex}: {dict(n)}")
    a.out.mkdir(parents=True, exist_ok=True)
    with open(a.out / "crops.csv", "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, fieldnames=["file", "split", "class", "driver", "label", "d",
                                           "source"])
        w.writeheader()
        w.writerows(rows)
    print("frames per class:", dict(seen))
    for sp in ("train", "val", "test"):
        print(f"{sp:5s}", {c: counts[(sp, c)] for c in ("food", "cup", "empty")})
    print(f"crops -> {a.out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
