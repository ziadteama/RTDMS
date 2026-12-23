"""Timing grids (action truth, possession truth) re-run with det_v2d scores instead of YOLO11s.

Imports texting_timing / texting_timing_possession unchanged; only p is swapped for the cache
from texting_v2d_cache, with the same valid mask and clock as grip-v1. Dev set, not independent.
"""

import json
from itertools import product

import numpy as np
from texting_timing import RULE, Window, choose, control, events, load, report
from texting_timing_possession import (
    RULE as P_RULE,
)
from texting_timing_possession import (
    auc,
    classify,
    frame_scores,
    read_labels,
    score,
)
from texting_timing_possession import choose as p_choose
from texting_v2d_cache import CACHE, check_alignment

HIGHS = (0.25, 0.4, 0.5)
SHIPPED = "shipped|W1|f0.6|h0.4|reset"
NOTE = ("shipped = Window(1, 0.6, 0.40, reset): 5-tick 1 s window, 60% on, off at 30%, needs 3 "
        "valid ticks. Real rule runs per frame (not 5 Hz) with 0.6 s coverage, pops samples "
        "older than 1.0 s inclusive (up to 6 samples), and off-hysteresis 0.3. Numerically "
        "identical config to reset|W1|f0.6|h0.4.")


def swap(data):
    """grip-v1 (v, t, p, ok) -> same with det_v2d p. Asserts source and t match."""
    out = []
    for i, (v, t, _, ok) in enumerate(data):
        with np.load(CACHE / f"val-{i}.npz") as z:
            if z["source"].item() != v["file"]:
                raise ValueError("source drift")
            check_alignment(z["t"], t)
            p = np.asarray(z["p"], np.float64)
        if not ((p >= 0) & (p <= 1)).all():
            raise ValueError("p range")
        out.append((v, t, p, ok))
    return out


def configs():
    yield "control", dict(variant="control"), control
    for mode, w, f, h in product(("reset", "hold"), (1, 2, 3, 5), (0.6, 0.8), HIGHS):
        meta = dict(variant=mode, W=w, f=f, high=h)
        yield f"{mode}|W{w}|f{f}|h{h}", meta, lambda w=w, f=f, h=h, m=mode: Window(w, f, h, m).step
    yield SHIPPED, dict(variant="shipped", W=1, f=0.6, high=0.4), lambda: Window(1, 0.6, 0.4,
                                                                                  "reset").step


def action_grid(data):
    rows = {}
    for name, meta, make in configs():
        got = [r for v, t, p, ok in data for r in events(v, t, p, ok, make)]
        rows[name] = dict(meta, **report(got, meta.get("W") if meta["variant"] != "control"
                                         else None))
    return rows


def possession_grid(data, info):
    return {name: dict(meta, **score(data, info, make)) for name, meta, make in configs()}


def frame_auc(videos, data, frames):
    sc = frame_scores(videos, data, frames)
    held = [p for lab, p in sc if lab == "held_phone"]
    none = [p for lab, p in sc if lab == "no_phone"]
    rest = [p for lab, p in sc if lab != "held_phone"]
    return dict(held_n=len(held), no_phone_n=len(none), auc_held_vs_no_phone=auc(held, none),
                auc_held_vs_all_other=auc(held, rest))


def ranked_skip_shipped(ranked):
    return [(k, r) for k, r in ranked if k != SHIPPED]


def main():
    data = swap(list(load()))
    videos = [d[0] for d in data]
    frames = read_labels()
    info = classify(videos, frames)
    dump = dict(default=int, allow_nan=False, indent=2)
    with np.load(CACHE / "val-0.npz") as z:
        backend = str(z["backend"].item())
    act = action_grid(data)
    ranked = ranked_skip_shipped(choose(act))
    (CACHE / "grid_action.json").write_text(json.dumps(dict(
        rule=RULE, scores="det_v2d " + backend, note=NOTE, best=ranked[0][0] if ranked else None,
        ranked=[k for k, _ in ranked], rows=act), **dump))
    pos = possession_grid(data, info)
    pranked = ranked_skip_shipped(p_choose(pos))
    (CACHE / "grid_possession.json").write_text(json.dumps(dict(
        rule=P_RULE, scores="det_v2d " + backend, note=NOTE,
        best=pranked[0][0] if pranked else None, ranked=[k for k, _ in pranked],
        frame_auc=frame_auc(videos, data, frames), rows=pos), **dump))
    print("action best", ranked[0][0] if ranked else None, "| possession best",
          pranked[0][0] if pranked else None)


if __name__ == "__main__":
    main()
