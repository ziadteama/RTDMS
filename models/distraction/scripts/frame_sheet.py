#!/usr/bin/env python3
"""One contact sheet of extract_frames.py output: a few frames per driver, spread over time,
numbered, with the driver id. For eyeballing what a label really shows.

    python scripts/frame_sheet.py D:/rtdms-data/driveact/images/all --label eating --per-driver 3

Writes <folder>/../sheet_<label>.jpg and a .csv (number -> file) next to it.
"""

from __future__ import annotations

import argparse
import csv
from collections import defaultdict
from pathlib import Path

import cv2
import numpy as np


def main() -> int:
    p = argparse.ArgumentParser()
    p.add_argument("folder", type=Path)
    p.add_argument("--label", default="eating")
    p.add_argument("--per-driver", type=int, default=3)
    p.add_argument("--cols", type=int, default=9)
    p.add_argument("--tile", type=int, default=320, help="tile width in px")
    a = p.parse_args()

    by_driver: dict[str, list[Path]] = defaultdict(list)
    for f in sorted(a.folder.glob(f"*__{a.label}__*.jpg")):
        by_driver[f.name.split("__")[1]].append(f)
    if not by_driver:
        raise SystemExit(f"no *__{a.label}__*.jpg in {a.folder}")
    picks = []
    for drv in sorted(by_driver, key=lambda d: [int(x) if x.isdigit() else x
                                                for x in d.replace("-", " ").split()]):
        fs = by_driver[drv]
        idx = np.linspace(0, len(fs) - 1, min(a.per_driver, len(fs))).round().astype(int)
        picks += [(drv, fs[i]) for i in dict.fromkeys(idx)]

    tiles, rows = [], []
    for n, (drv, f) in enumerate(picks, 1):
        img = cv2.imread(str(f))
        h, w = img.shape[:2]
        img = cv2.resize(img, (a.tile, round(h * a.tile / w)), interpolation=cv2.INTER_AREA)
        cv2.rectangle(img, (0, 0), (a.tile, 26), (0, 0, 0), -1)
        cv2.putText(img, f"{n}  {drv}", (6, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255),
                    1, cv2.LINE_AA)
        tiles.append(img)
        rows.append({"number": n, "driver": drv, "file": f.name})
    th = max(t.shape[0] for t in tiles)
    tiles = [cv2.copyMakeBorder(t, 0, th - t.shape[0], 0, 0, cv2.BORDER_CONSTANT) for t in tiles]
    blank = np.zeros_like(tiles[0])
    tiles += [blank] * (-len(tiles) % a.cols)
    sheet = np.vstack([np.hstack(tiles[i:i + a.cols]) for i in range(0, len(tiles), a.cols)])

    out = a.folder.parent / f"sheet_{a.label}.jpg"
    cv2.imwrite(str(out), sheet, [cv2.IMWRITE_JPEG_QUALITY, 85])
    with open(out.with_suffix(".csv"), "w", newline="", encoding="utf8") as fh:
        w = csv.DictWriter(fh, fieldnames=["number", "driver", "file"])
        w.writeheader()
        w.writerows(rows)
    print(f"{len(rows)} frames from {len(by_driver)} drivers -> {out}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
