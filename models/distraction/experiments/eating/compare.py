"""Is a new variant really better? Mean recall over several false-alarm budgets, by driver.

    python compare.py old.npz new.npz ...      # each: p, t, vid (out-of-fold, same videos)

One threshold is shared by both datasets. A single budget jumps by several events with tiny score
changes; the mean over budgets does not. The range of the difference resamples drivers.
"""

from __future__ import annotations

import json
import sys

import numpy as np

from episodes import ROOT
from report import videos
from score import score

BUDGETS = (1, 2, 3, 4, 5, 6, 8)
GRID = np.concatenate([np.arange(0.05, 0.95, 0.015), np.arange(0.95, 1, 0.01)])


def counts(vids, vid, t, p):
    """(threshold, video, [caught, events, false alarms, hours])."""
    out = np.zeros((len(GRID), len(vids), 4))
    for i, thr in enumerate(GRID):
        for j, v in enumerate(videos(vids, vid, t, p, thr)):
            s = score([v])
            out[i, j] = s["caught"], s["events"], s["false_alarms"], s["fa_hours"]
    return out


def summary(c, kind, w):
    """Mean recall over the budgets for each dataset, thresholds shared (w: video weights)."""
    tot = [(c[:, kind == k] * w[kind == k][None, :, None]).sum(1) for k in "sd"]
    rate = np.mean([x[:, 2] / x[:, 3] for x in tot], 0)
    recall = [x[:, 0] / x[:, 1] for x in tot]
    return np.array([[r[rate <= b].max(initial=0) for b in BUDGETS] for r in recall])


if __name__ == "__main__":
    vids = json.loads(str(np.load(ROOT / "feat/windows.npz")["videos"]))
    kind = np.array([v["name"][0] for v in vids])
    who = np.array([v["name"].rsplit("_", 1)[0] for v in vids])
    groups = [np.unique(who[kind == k]) for k in "sd"]
    runs = [counts(vids, d["vid"], d["t"], d["p"]) for d in map(np.load, sys.argv[1:])]
    rng = np.random.default_rng(0)
    draws = []
    for _ in range(300):
        drawn = np.concatenate([rng.choice(g, len(g)) for g in groups])
        n = dict(zip(*np.unique(drawn, return_counts=True), strict=True))
        draws.append(np.array([n.get(x, 0) for x in who], float))
    base = np.array([summary(runs[0], kind, w).mean() for w in draws])
    for name, c in zip(sys.argv[1:], runs):
        s = summary(c, kind, np.ones(len(vids)))
        d = np.array([summary(c, kind, w).mean() for w in draws]) - base
        print(f"{name[-34:]:34s} SynDD {s[0].mean():.3f} (at 5/h {s[0][4]:.2f}, 2/h {s[0][1]:.2f})  "
              f"D&A {s[1].mean():.3f} (at 5/h {s[1][4]:.2f}, 2/h {s[1][1]:.2f})  "
              f"mean {s.mean():.3f}  change [{np.quantile(d, .05):+.3f}, {np.quantile(d, .95):+.3f}]")
