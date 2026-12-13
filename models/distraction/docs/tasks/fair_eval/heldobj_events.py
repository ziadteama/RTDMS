"""Alert events of the two IR-run models whose weights and per-frame inputs live only in the
RTDMS-held-object worktree (branch overnight/held-object, commit 9bca553), regenerated with THAT
code, read-only:

  IR-4 drinking  = cup model camsim_light (nano/pt) on the saved per-frame predictions
                   (_held_data/ir/camsim_light/predictions: SynDD val/test videos + DAD clips),
                   phone veto (overnight_fusion.apply with the v2 phone rows), DrinkingRule with the
                   params picked on IR validation (results.json candidate_val: p 0.5, x 10, w 0.3).
  Eating GRU     = IR eating head (eat_head.pt on the hardneg1500 backbone features) over the saved
                   hand-at-mouth crops (_held_data/ir/eat/<split>), the fusion changes KEPT in
                   eat_fusion.json (E-2 phone veto, E-4 no eating while drinking), and the final
                   params picked on validation (eat_fusion.json final_params); onsets with the 30 s
                   refractory of ir_eat_train.score.

Nothing is written into the held-object worktree (its log() is never called).
Output: D:/rtdms-data/fair_eval/heldobj_events.json
"""
from __future__ import annotations

import importlib
import json
import sys
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

HO_SRC = C.HELD_OBJ.parent / "src"
sys.path[:0] = [str(HO_SRC), str(HO_SRC.parents[1] / "scripts"), str(HO_SRC.parents[1] / "experiments")]


def events_from_rule(frames, rule):
    ev, start = [], None
    for f in frames:
        active, onset = rule.update(f["t"], f["near"]["nano"], f["probs"].get("nano|nano/pt"), f["pitch"])
        if onset and start is None:
            start = f["t"]
        elif not active and start is not None:
            ev.append((start, f["t"]))
            start = None
    if start is not None:
        ev.append((start, frames[-1]["t"]))
    return ev


def ir4():
    import overnight_fusion as F
    from held_alerts import DrinkingRule

    root = F.OUT / "ir/camsim_light"
    params = json.loads((root / "results.json").read_text())["candidate_val"]["params"]
    rows = {}
    for ds, sp in (("syndd", "val"), ("syndd", "test"), ("dad", "test")):
        rows.update(F.phone_rows(ds, sp))
    scenes = [json.loads(p.read_text()) for p in sorted((root / "predictions").glob("*.json"))]
    scenes = F.apply(scenes, rows, True, None)
    out = {"syndd": {}, "dad": {}}
    from collections import defaultdict, deque
    baselines = defaultdict(lambda: deque(maxlen=300))
    for s in scenes:
        rule = DrinkingRule(**params)
        rule.baseline = baselines[s["job"]["driver"]]
        out[s["job"]["dataset"]][s["job"]["clip"]] = events_from_rule(s["frames"], rule)
    return dict(params=params, events=out)


def eat_gru():
    import torch

    E = importlib.import_module("ir_eat_train")
    FU = importlib.import_module("ir_eat_fusion")
    F = importlib.import_module("overnight_fusion")
    fus = json.loads((F.OUT / "ir/eat_fusion.json").read_text())
    kept = [x["change"] for x in fus["log"] if x["kept"]]
    thr, m = fus["final_params"]
    fz = E.Featurizer()
    out = {}
    for split in ("val", "test"):
        vids = E.load_split(split, fz)
        dim = next(v["feats"].shape[1] for v in vids if len(v["feats"]))
        head = E.Head(dim)
        head.load_state_dict(torch.load(F.OUT / "ir/eat_head.pt"))
        head = head.to(E.DEV).eval()
        probs = [E.eat_probs(head, v, dim) for v in vids]
        masks = [np.zeros(len(v["t"]), bool) for v in vids]
        rows = F.phone_rows("syndd", split)
        if any(k.startswith("E-2") for k in kept):
            masks = [a | b for a, b in zip(masks, FU.phone_mask(vids, rows), strict=True)]
        if any(k.startswith("E-3") for k in kept):
            raise SystemExit("E-3 kept: its threshold is not stored; not reproduced")
        if any(k.startswith("E-4") for k in kept):
            masks = [a | b for a, b in zip(masks, FU.drink_mask(vids, split), strict=True)]
        probs = FU.masked(vids, probs, masks)
        for v, p in zip(vids, probs, strict=True):
            ons, last = [], -1e9
            for i, t in enumerate(v["t"]):
                if i + 1 >= m and p[i - m + 1:i + 1].mean() > thr and t - last >= 30:
                    ons.append(float(t))
                    last = t
            out[v["clip"]] = [(a, a) for a in ons]
    return dict(kept_changes=kept, thr=thr, m=m, events=out)


if __name__ == "__main__":
    res = {"ir4": ir4(), "eat_gru": eat_gru()}
    C.CACHE.mkdir(parents=True, exist_ok=True)
    (C.CACHE / "heldobj_events.json").write_text(json.dumps(res, indent=1, default=float))
    print("ir4", res["ir4"]["params"], len(res["ir4"]["events"]["syndd"]), len(res["ir4"]["events"]["dad"]))
    print("eat", res["eat_gru"]["kept_changes"], res["eat_gru"]["thr"], res["eat_gru"]["m"],
          len(res["eat_gru"]["events"]))
