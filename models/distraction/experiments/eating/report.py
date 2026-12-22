"""Events from out-of-fold window scores: the recall / false-alarm curve and one operating point.

    python report.py both [motion image ...] [--budget 5] [--tag-stem windows]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402
from score import score  # noqa: E402

HOLD_S = 20.0


def onsets(t, p, thr: float, hold: float = HOLD_S, need: int = 1, within: float = 60.0):
    """Flag starts. need=2: the second confident bite within `within` seconds starts it."""
    out, on_until, bites = [], -1e9, []
    for tt, pp in zip(t, p):
        if pp < thr:
            continue
        bites = [b for b in bites if tt - b <= within] + [tt]
        if tt <= on_until:
            on_until = tt + hold
        elif len(bites) >= need:
            out.append(float(tt))
            on_until = tt + hold
    return out


def videos(vids, vid, t, p, thr, kind="", **kw):
    out = []
    for i, v in enumerate(vids):
        if v["name"].startswith(kind):
            m = vid == i
            out.append({"name": v["name"], "driver": v["name"].rsplit("_", 1)[0],
                        "duration": v["duration"], **v["labels"],
                        "onsets": onsets(t[m], p[m], thr, **kw)})
    return out


def at_budget(vids, vid, t, p, budget, kind="", **kw):
    """Lowest threshold whose false alarms per hour stay within the budget."""
    best = None
    for thr in np.unique(np.round(np.quantile(p, np.linspace(0.3, 1, 200)), 4))[::-1]:
        s = score(videos(vids, vid, t, p, thr, kind, **kw))
        if s["fa_per_h"] > budget:
            break
        best = (float(thr), s)
    return best


def line(name, thr, s) -> str:
    return (f"{name:22s} thr {thr:.3f} caught {s['caught']}/{s['events']} = {s['recall']:.2f} "
            f"[{s['recall_lo']:.2f}, {s['recall_hi']:.2f}]  FA/h {s['fa_per_h']:.1f} "
            f"[{s['fa_lo']:.1f}, {s['fa_hi']:.1f}] in {s['fa_hours']:.1f} h  "
            f"F1 {s['f1'] or 0:.2f}  delay {s['delay_median'] or 0:.1f}s")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("tags", nargs="+")
    ap.add_argument("--stem", default="windows")
    args = ap.parse_args()
    vids = json.loads(str(np.load(ROOT / "feat" / f"{args.stem}.npz")["videos"]))
    probs = {tag: np.load(ROOT / "runs" / tag / "oof.npz") for tag in args.tags}
    first = probs[args.tags[0]]
    table = {tag: d["prob"][:, 1] for tag, d in probs.items()}
    if len(table) > 1:
        table["mean of all"] = np.mean(list(table.values()), 0)
    for kind in ("syndd", "dna"):
        for tag, p in table.items():
            ok = np.isfinite(p)
            for budget in (2, 5, 10, 20):
                got = at_budget(vids, first["vid"][ok], first["t"][ok], p[ok], budget, kind)
                if got:
                    print(line(f"{kind} {tag} <={budget}", *got))
            if got:
                print("   false alarms at the last row:",
                      dict(sorted(got[1]["fa_by_label"].items(), key=lambda kv: -kv[1])[:8]))
