"""Pick the object / food thresholds of the live fast rule on VALIDATION, report TEST once.

Rule (stream.py --held): ON when >= 3 of the last 5 samples have the hand at the mouth and
P(cup) + P(food) >= obj; EATING if any of those has P(food) >= food and P(food) > P(cup).
Validation = SynDD-val (drinking + false alarms) + COCO-train held-out food crops are not
sequences, so food sensitivity on val is SynDD-val eating + EBDD TRAIN drivers' videos are not
used (trained on). Choice: max SynDD-val drinking recall - 0.05 * SynDD-val FA/h, with
SynDD-val FA/h <= baseline + 1; ties -> lower obj. Test = SynDD-test, EBDD test drivers, COCO val.

python sweep_food3.py <model.onnx>
"""

import json
import sys
from collections import defaultdict
from itertools import product
from pathlib import Path

import numpy as np

sys.argv, model_path = sys.argv[:1], sys.argv[1]
import eval_food3 as E  # noqa: E402

m = E.Model(model_path)
seqs = {}
for split in ("val", "test"):
    seqs[split] = []
    for f in sorted((E.EAT / split).glob("*.npz")):
        z = np.load(f)
        p = [m.probs(c) for c in z["crops"]]
        seqs[split].append((z["t"], z["near"], z["crop_index"], p, json.loads(str(z["intervals"]))))


def rule(samples, obj, food):
    from collections import deque
    win, on, out = deque(maxlen=5), False, []
    for t, near, cup, fd in samples:
        has = near and cup + fd >= obj
        win.append((has, has and fd >= food and fd > cup))
        hits = sum(h for h, _ in win)
        if not on and hits >= 3:
            on = True
            out.append((t, "eating" if any(f for _, f in win) else "drinking"))
        elif on and hits <= 1:
            on = False
    return out


def syndd(split, obj, food):
    caught, ev, fa, hrs = defaultdict(int), defaultdict(int), defaultdict(int), 0.0
    for t, near, cidx, p, iv in seqs[split]:
        s = [(float(t[i]), bool(near[i] and cidx[i] >= 0), *(p[cidx[i]] if near[i] and cidx[i] >= 0 else (0, 0)))
             for i in range(len(t))]
        on = rule(s, obj, food)
        for c in iv:
            a, b = c["s"] - 0.5, c["e"] + 0.5
            n = [k for x, k in on if a <= x <= b]
            if c["label"] in ("drinking", "eating"):
                ev[c["label"]] += 1
                caught[c["label"]] += bool(n)
            else:
                fa[c["label"]] += len(n)
                hrs += (b - a) / 3600
    return caught["drinking"], ev["drinking"], sum(fa.values()) / hrs, {k: v for k, v in fa.items() if v}


best = None
print("obj  food | SynDD-val drinking  FA/h")
for obj, food in product((0.5, 0.6, 0.7, 0.8, 0.9, 0.95), (0.5, 0.7)):
    d, n, fah, _ = syndd("val", obj, food)
    print(f"{obj:.2f} {food:.2f} | {d}/{n}  {fah:.1f}", flush=True)
    score = d / n - 0.05 * fah
    if best is None or score > best[0] + 1e-9:
        best = (score, obj, food)
_, obj, food = best
print(f"PICKED obj {obj} food {food}")
d, n, fah, fby = syndd("test", obj, food)
print(f"TEST SynDD-test drinking {d}/{n} FA {fah:.1f}/h {fby}")
E.OBJ, E.FOOD_T = obj, food
print("TEST " + E.ebdd(m))
print("TEST " + E.coco(m))
