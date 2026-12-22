"""Small grey pictures of the mouth and hand for every hand-at-mouth window.

    python crops.py [--stem windows]     -> feat/crops_<stem>.npy (windows, STEPS, SIZE, SIZE) uint8
"""

from __future__ import annotations

import argparse
import json
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402
from signals import frames  # noqa: E402

from rtdms_distraction.eating import SIZE, STEPS, crop  # noqa: E402


def one(job) -> np.ndarray:
    name, geo = job
    cv2.setNumThreads(1)
    out = np.zeros((len(geo), STEPS, SIZE, SIZE), np.uint8)
    want: dict[int, list] = {}
    for i, g in enumerate(geo):
        for j, (f, mx, my, fh) in enumerate(g):
            if f >= 0:
                want.setdefault(int(f), []).append((i, j, mx, my, fh))
    for n, frame in enumerate(frames(ROOT / "v10" / f"{name}.mp4")):
        for i, j, mx, my, fh in want.get(n, ()):
            out[i, j] = crop(frame[:, :, 0], (mx, my), fh)
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", default="windows")
    ap.add_argument("--workers", type=int, default=14)
    args = ap.parse_args()
    stem = args.stem
    data = np.load(ROOT / "feat" / f"{stem}.npz")
    vids = json.loads(str(data["videos"]))
    jobs = [(v["name"], data[f"geo_{i}"]) for i, v in enumerate(vids)]
    with Pool(args.workers) as pool:
        parts = pool.map(one, jobs, chunksize=1)
    all_crops = np.concatenate(parts)
    np.save(ROOT / "feat" / f"crops_{stem}.npy", all_crops)
    empty = np.mean(all_crops.reshape(len(all_crops), -1).max(1) == 0)
    print(stem, all_crops.shape, f"empty {empty:.3f}")
