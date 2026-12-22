"""Score the shipped files (models/eating_v1, run by OpenCV as on the Pi) on a prepared set.

    python episodes.py --which final --stem final && python crops.py --stem final
    python evaluate.py final
"""

from __future__ import annotations

import argparse
import json
import os
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

from episodes import ROOT
from report import line, videos
from score import score

from rtdms_distraction.eating_model import load_judge

FOLDER = Path(__file__).resolve().parents[2] / "models/eating_v1"


def one(job):
    path, x, first = job
    cv2.setNumThreads(1)
    judge = load_judge(FOLDER)
    crops = np.load(path, mmap_mode="r")
    return [judge(row, [c if c.any() else None for c in np.asarray(crops[first + k])])
            for k, row in enumerate(x)]


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("stem")
    ap.add_argument("--workers", type=int, default=8)
    args = ap.parse_args()
    data = np.load(ROOT / "feat" / f"{args.stem}.npz")
    vids = json.loads(str(data["videos"]))
    jobs, first = [], 0
    for i in range(len(vids)):
        jobs.append((str(ROOT / "feat" / f"crops_{args.stem}.npy"), data[f"x_{i}"], first))
        first += len(data[f"x_{i}"])
    with Pool(args.workers) as pool:
        p = np.concatenate([np.array(r) for r in pool.map(one, jobs, chunksize=1)])
    vid = np.concatenate([np.full(len(j[1]), i) for i, j in enumerate(jobs)])
    t = np.concatenate([data[f"t_{i}"] for i in range(len(vids))])
    out = ROOT / "runs/evaluate"
    os.makedirs(out, exist_ok=True)
    np.savez(out / f"{args.stem}.npz", p=p, t=t, vid=vid)
    thr = load_judge(FOLDER).threshold
    print("OpenCV", cv2.__version__, "windows", len(p))
    for kind in ("syndd", "dna"):
        part = [v for v in videos(vids, vid, t, p, thr, kind)]
        if part:
            s = score(part)
            print(line(f"{args.stem} {kind}", thr, s))
            print("   drivers", len({v["driver"] for v in part}), "videos", len(part),
                  "false alarms", dict(sorted(s["fa_by_label"].items(), key=lambda kv: -kv[1])))
            print("   missed", [(m[0], round(m[1]), round(m[2])) for m in s["missed"]])
