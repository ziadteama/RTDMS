"""Steady clips: every picture of a window cut with the same box, 10 per second, newest last.

    python steady.py [--stem windows]     -> feat/steady_<stem>.npy (windows, 40, 128, 128) uint8

The first version cut each picture around that picture's own mouth. When the face mesh drops out the
box jumps, and the picture network sees movement that never happened.

Tried on 22 Dec 2026 and not shipped: no gain in cross-validation (compare.py).
"""

from __future__ import annotations

import argparse
import json
from multiprocessing import Pool

import cv2
import numpy as np

from episodes import FPS, ROOT
from signals import frames

from rtdms_distraction.eating import CROP_DOWN, CROP_SIDE, SIZE

LONG = 40  # 4 s


def clip_box(spots: list):
    """One (centre, side) for a whole window from its (mouth, face height) samples, or None.

    The median ignores the moments when the face mesh drops out and the size estimate jumps."""
    seen = [(m[0], m[1], fh) for m, fh in (s for s in spots if s is not None)]
    if not seen:
        return None
    x, y, fh = np.median(np.array(seen, float), 0)
    return (float(x), float(y + CROP_DOWN * fh)), float(CROP_SIDE * fh)


def cut(gray: np.ndarray, center, side: float) -> np.ndarray:
    """Square picture of a fixed box, edge pixels repeated outside the image."""
    side = max(8, int(round(side)))
    x, y = int(round(center[0] - side / 2)), int(round(center[1] - side / 2))
    h, w = gray.shape
    part = gray[max(0, y):max(0, min(h, y + side)), max(0, x):max(0, min(w, x + side))]
    if part.size == 0:
        return np.zeros((SIZE, SIZE), np.uint8)
    part = cv2.copyMakeBorder(part, max(0, -y), max(0, y + side - h), max(0, -x),
                              max(0, x + side - w), cv2.BORDER_REPLICATE)
    return cv2.resize(part, (SIZE, SIZE), interpolation=cv2.INTER_AREA)


def stretch(pictures: np.ndarray) -> np.ndarray:
    """Same contrast stretch for the whole clip, so the light does not flicker."""
    used = pictures.reshape(len(pictures), -1).any(1)
    if not used.any():
        return pictures
    lo, hi = np.percentile(pictures[used][:, ::4, ::4], (1, 99))
    if hi - lo < 8:
        return pictures
    out = np.clip((pictures.astype(np.float32) - lo) * (255 / (hi - lo)), 0, 255).astype(np.uint8)
    out[~used] = 0
    return out


def one(job) -> str:
    stem, name, geo, times, first = job
    cv2.setNumThreads(1)
    out = np.lib.format.open_memmap(ROOT / "feat" / f"steady_{stem}.npy", mode="r+")
    want: dict[int, list] = {}
    part = np.zeros((len(geo), LONG, SIZE, SIZE), np.uint8)
    for i, (g, t) in enumerate(zip(geo, times, strict=True)):
        box = clip_box([None if s[0] < 0 else (s[1:3], s[3]) for s in g])
        end = int(round(t * FPS))
        for j in range(LONG):
            if box is not None and end - LONG + 1 + j >= 0:
                want.setdefault(end - LONG + 1 + j, []).append((i, j, box))
    for n, frame in enumerate(frames(ROOT / "v10" / f"{name}.mp4")):
        for i, j, box in want.get(n, ()):
            part[i, j] = cut(frame[:, :, 0], *box)
    for i in range(len(part)):
        part[i] = stretch(part[i])
    out[first:first + len(part)] = part
    return name


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--stem", default="windows")
    ap.add_argument("--workers", type=int, default=12)
    args = ap.parse_args()
    data = np.load(ROOT / "feat" / f"{args.stem}.npz")
    vids = json.loads(str(data["videos"]))
    jobs, first = [], 0
    for i, v in enumerate(vids):
        jobs.append((args.stem, v["name"], data[f"geo_{i}"], data[f"t_{i}"], first))
        first += len(data[f"t_{i}"])
    np.lib.format.open_memmap(ROOT / "feat" / f"steady_{args.stem}.npy", mode="w+",
                              dtype=np.uint8, shape=(first, LONG, SIZE, SIZE)).flush()
    with Pool(args.workers) as pool:
        for k, _ in enumerate(pool.imap_unordered(one, jobs)):
            pass
    print(args.stem, first, "windows,", k + 1, "videos")
