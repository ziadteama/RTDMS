"""One threshold for both cabins, and an honest estimate of it.

    python choose.py motion2 x3d [--weight 0.5] [--budget 5]

The Pi cannot know which dataset it resembles, so the threshold is shared. "nested" chooses the
threshold on four folds and counts events on the fifth, so no driver helps to set their own.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402
from report import line, videos  # noqa: E402
from score import score  # noqa: E402
from train import fold_of  # noqa: E402

KINDS = ("syndd", "dna")


def pick(vids, vid, t, p, keep, budget, grid) -> float:
    """Lowest threshold where the mean of the two false-alarm rates stays within the budget."""
    best = float(grid[-1])
    for thr in grid[::-1]:
        rate = [score([v for v, k in zip(videos(vids, vid, t, p, thr), keep)
                       if k and v["name"].startswith(kind)])["fa_per_h"] for kind in KINDS]
        if np.mean(rate) > budget:
            break
        best = float(thr)
    return best


def nested(vids, vid, t, p, budget, grid):
    fold, out, thrs = fold_of(vids), [], []
    for k in range(5):
        thr = pick(vids, vid, t, p, fold != k, budget, grid)
        thrs.append(thr)
        out += [v for v, f in zip(videos(vids, vid, t, p, thr), fold) if f == k]
    return out, thrs


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("motion")
    ap.add_argument("video")
    ap.add_argument("--weights", default="0,0.3,0.5,0.7,1")
    ap.add_argument("--budgets", default="2,5")
    args = ap.parse_args()
    vids = json.loads(str(np.load(ROOT / "feat/windows.npz")["videos"]))
    a, b = (np.load(ROOT / "runs" / tag / "oof.npz") for tag in (args.motion, args.video))
    for w in map(float, args.weights.split(",")):
        p = w * a["prob"][:, 1] + (1 - w) * b["prob"][:, 1]
        grid = np.round(np.arange(0.1, 0.96, 0.02), 3)
        for budget in map(float, args.budgets.split(",")):
            out, thrs = nested(vids, a["vid"], a["t"], p, budget, grid)
            for kind in KINDS:
                s = score([v for v in out if v["name"].startswith(kind)])
                print(line(f"w={w} <={budget:g} {kind}", np.mean(thrs), s), flush=True)
