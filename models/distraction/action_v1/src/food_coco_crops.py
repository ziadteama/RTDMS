"""Hand-at-mouth crops from COCO 2017 with ground-truth keypoints and object boxes.

Per person (keypoints labelled): mouth + face height from the head points (held_runtime.pose_mouth,
the D26 fit), hand point from wrist + elbow (hand_geometry); hand within K = 1.25 face heights of
the mouth -> crop square (same geometry as the Pi). Label from COCO boxes near the hand or mouth:
  food        a food box (banana ... cake) within 0.35 face heights of the hand point or mouth;
  cup_bottle  a bottle / wine glass / cup box likewise (and no food);
  empty_hand  no food / drink / other held-object box near (phones count as empty, as before).
Boxes larger than 2.5x the crop (a pizza on the table) are ignored.

train2017 -> train, val2017 -> test (held out). Images are fetched one by one from
images.cocodataset.org (only the ones that yield a crop), cached under D:/rtdms-data/coco/full.

python food_coco_crops.py  -> _held_data/food/coco/<split>/<label>/<image>_<person>.jpg + manifest.csv
"""

import csv
import json
import sys
import urllib.request
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from held_runtime import K, hand_geometry, pose_mouth, square_cover  # noqa: E402

DIST = HERE.parents[1]
ROOT = Path("D:/rtdms-data/coco/full")
OUT = HERE.parent / "_held_data/food/coco"
FIT = json.loads((DIST / "models/held_v1/mouth_fit.json").read_text())
FOOD = {52, 53, 54, 55, 56, 57, 58, 59, 60, 61}  # banana apple sandwich orange broccoli carrot hot dog pizza donut cake
DRINK = {44, 46, 47}  # bottle wine glass cup
OTHER_HELD = {48, 49, 50, 89, 90, 43, 87}  # fork knife spoon hair drier toothbrush tennis racket scissors: not empty
NEAR = 0.35
EMPTY_PER_SPLIT = {"train": 2000, "test": 400}


def box_dist(b, p):
    x, y, w, h = b
    dx = max(x - p[0], 0, p[0] - (x + w))
    dy = max(y - p[1], 0, p[1] - (y + h))
    return float(np.hypot(dx, dy))


def candidates(split):
    tag = "train2017" if split == "train" else "val2017"
    kp_js = json.loads((ROOT / f"annotations/person_keypoints_{tag}.json").read_text())
    inst = json.loads((ROOT / f"annotations/instances_{tag}.json").read_text())
    boxes = defaultdict(list)
    for a in inst["annotations"]:
        boxes[a["image_id"]].append((a["category_id"], a["bbox"]))
    files = {im["id"]: im["file_name"] for im in kp_js["images"]}
    out = []
    for a in kp_js["annotations"]:
        if a.get("iscrowd") or a["num_keypoints"] < 5:
            continue
        k = np.array(a["keypoints"], float).reshape(17, 3)
        k[:, 2] = (k[:, 2] > 0).astype(float)  # labelled (visible or occluded) -> confident
        got = pose_mouth(k, FIT)
        if got is None:
            continue
        mouth, fh = got
        d, crop = hand_geometry(k, mouth, fh)
        if d is None or d > K or crop is None:
            continue
        center, side = crop
        hand = 2 * center - mouth
        label, area = "empty_hand", side * side
        near = [(c, b) for c, b in boxes[a["image_id"]]
                if b[2] * b[3] <= 2.5 * area and min(box_dist(b, hand), box_dist(b, mouth)) <= NEAR * fh]
        cats = {c for c, _ in near}
        if cats & FOOD:
            label = "food"
        elif cats & DRINK:
            label = "cup_bottle"
        elif cats & OTHER_HELD:
            continue
        out.append(dict(image_id=a["image_id"], file=files[a["image_id"]], ann=a["id"], label=label,
                        cx=float(center[0]), cy=float(center[1]), side=float(side), tag=tag, d=round(d, 3)))
    return out


def fetch(c):
    p = ROOT / c["tag"] / c["file"]
    if p.exists() and p.stat().st_size > 0:
        return p
    local = Path("D:/rtdms-data/coco/coco/images") / c["tag"] / c["file"]
    if local.exists():
        return local
    p.parent.mkdir(parents=True, exist_ok=True)
    for _ in range(3):
        try:
            urllib.request.urlretrieve(f"http://images.cocodataset.org/{c['tag']}/{c['file']}", p)
            return p
        except Exception:  # noqa: BLE001
            continue
    return None


def main():
    rng = np.random.default_rng(0)
    rows = []
    for split in ("test", "train"):
        cands = candidates(split)
        by = defaultdict(list)
        for c in cands:
            by[c["label"]].append(c)
        empties = by["empty_hand"]
        rng.shuffle(empties)
        chosen = by["food"] + by["cup_bottle"] + empties[:EMPTY_PER_SPLIT[split]]
        print(f"[coco] {split}: candidates {Counter(c['label'] for c in cands)}; "
              f"fetching {len({c['file'] for c in chosen})} images", flush=True)
        with ThreadPoolExecutor(16) as ex:
            paths = list(ex.map(fetch, chosen))
        for c, p in zip(chosen, paths):
            if p is None:
                continue
            gray = cv2.imread(str(p), cv2.IMREAD_GRAYSCALE)
            if gray is None:
                continue
            img = square_cover(gray, np.array([c["cx"], c["cy"]]), c["side"])
            dest = OUT / split / c["label"] / f"{Path(c['file']).stem}_{c['ann']}.jpg"
            dest.parent.mkdir(parents=True, exist_ok=True)
            cv2.imwrite(str(dest), img)
            rows.append(dict(file=str(dest.relative_to(OUT)), split=split, label=c["label"],
                             image=c["file"], d=c["d"]))
        print(f"[coco] {split}: wrote {Counter(r['label'] for r in rows if r['split'] == split)}", flush=True)
    OUT.mkdir(parents=True, exist_ok=True)
    with open(OUT / "manifest.csv", "w", newline="", encoding="utf8") as f:
        wr = csv.DictWriter(f, fieldnames=list(rows[0]))
        wr.writeheader()
        wr.writerows(rows)
    print("[coco] done", flush=True)


if __name__ == "__main__":
    main()
