"""Val-only k-of-n vote search on cached large scores. Filter never sees labels."""

import argparse
import json
from math import ceil, isfinite

import numpy as np
from texting_select import load, modeldir
from texting_wide_data import OUT
from texting_wide_eval import evaluate

NS = (5, 10, 15, 20)
FRACS = (0.3, 0.5, 0.7)
HS = (0.08, 0.15, 0.25, 0.4, 0.55, 0.7, 0.85)
GAP = 0.25
DWELL = 0.0


def ks(n):
    return tuple(ceil(frac * n) for frac in FRACS)


def vote(t, p, valid, n, h):
    """Causal k-window vote fraction. Fixed denominator n. Clear on invalid or gap > 0.25."""
    if n < 1 or not 0 <= h <= 1:
        raise ValueError("vote")
    t = np.asarray(t, dtype=float)
    p = np.asarray(p, dtype=float)
    valid = np.asarray(valid, dtype=bool)
    if t.shape != p.shape or t.shape != valid.shape:
        raise ValueError("shape")
    out = np.empty(len(t), dtype=float)
    window = []
    last = None
    for i in range(len(t)):
        ti, pi = float(t[i]), float(p[i])
        ok = bool(valid[i]) and isfinite(ti) and isfinite(pi)
        if (not ok) or (last is not None and (ti <= last or ti - last > GAP)):
            window = []
        if not ok:
            out[i] = 0.0
            last = ti if isfinite(ti) else None
            continue
        window.append(pi >= h)
        if len(window) > n:
            del window[0]
        out[i] = sum(window) / n
        last = ti
    return out


def apply(data, n, h):
    return [(v, t, vote(t, p, valid, n, h), valid) for v, t, p, valid in data]


def search(data):
    rows = []
    for n in NS:
        for h in HS:
            voted = apply(data, n, h)
            for k in ks(n):
                row = evaluate("val", voted, k / n, DWELL)
                row["n"] = n
                row["k"] = k
                row["h"] = h
                rows.append(row)
    return rows


def run(root=None):
    root = OUT if root is None else root
    rows = search(load("val", "large", root))
    path = modeldir("large", root) / "evidence.json"
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
