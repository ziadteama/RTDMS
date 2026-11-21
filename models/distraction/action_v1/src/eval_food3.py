"""Compare held-object models with the LIVE fast rule (stream.py --held):
ON when >= 3 of the last 5 samples (~0.5 s) have the hand at the mouth AND an object
(P(cup) + P(food) >= 0.5); EATING if P(food) > P(cup) in any of those samples, else DRINKING.

  1. SynDD val+test (hand-at-mouth crop sequences, ~3.3/s): drinking / eating caught, false
     alarms/h over every other segment (yawns, phones, talking, ...).
  2. EBDD TEST drivers (real snacks, 10/s): eating videos caught as EATING; false alarms/h in
     their phone / texting / unattentive / attentive videos.
  3. COCO val2017 hand-at-mouth crops: per-crop recall of cup / empty / food.

python eval_food3.py <model.onnx> [<model.onnx> ...]   (2-class cup/empty or 3-class cup/empty/food)
"""

import csv
import json
import sys
from collections import defaultdict, deque
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort

HERE = Path(__file__).resolve().parent
FOOD = HERE.parent / "_held_data/food"
EAT = Path("C:/Users/youss/projects/RTDMS-held-object/models/distraction/action_v1/_held_data/ir/eat")
EBDD = Path("D:/rtdms-data/raw/ebdd/x/EBDD_Video_Database")
OBJ, FOOD_T = 0.5, 0.5  # live rule thresholds (sweep_food3.py sets them)


class Model:
    def __init__(self, path):
        self.s = ort.InferenceSession(str(path), providers=["CPUExecutionProvider"])
        self.inp = self.s.get_inputs()[0].name
        self.cache = {}

    def probs(self, img128):
        x = np.repeat((img128.astype(np.float32) / 255)[None, None], 3, 1)
        p = self.s.run(None, {self.inp: x})[0][0]
        return float(p[0]), float(p[2]) if len(p) > 2 else 0.0  # (cup, food)


def rule(samples):
    """samples: list of (t, near, cup, food) at the sampling rate -> list of (t, kind) onsets."""
    win, on, out = deque(maxlen=5), False, []
    for t, near, cup, food in samples:
        has = near and cup + food >= OBJ
        win.append((has, has and food >= FOOD_T and food > cup))
        hits = sum(h for h, _ in win)
        if not on and hits >= 3:
            on = True
            out.append((t, "eating" if any(f for _, f in win) else "drinking"))
        elif on and hits <= 1:
            on = False
    return out


def syndd(m):
    caught, ev, fa, hrs = defaultdict(int), defaultdict(int), defaultdict(int), 0.0
    for split in ("val", "test"):
        for f in sorted((EAT / split).glob("*.npz")):
            z = np.load(f)
            t, near, cidx, crops = z["t"], z["near"], z["crop_index"], z["crops"]
            p = [m.probs(c) for c in crops]
            s = [(float(t[i]), bool(near[i] and cidx[i] >= 0), *(p[cidx[i]] if near[i] and cidx[i] >= 0 else (0, 0)))
                 for i in range(len(t))]
            on = rule(s)
            for c in json.loads(str(z["intervals"])):
                a, b = c["s"] - 0.5, c["e"] + 0.5
                n = [k for x, k in on if a <= x <= b]
                if c["label"] in ("drinking", "eating"):
                    ev[c["label"]] += 1
                    caught[c["label"]] += bool(n)
                else:
                    fa[c["label"]] += len(n)
                    hrs += (b - a) / 3600
    return (f"SynDD drinking {caught['drinking']}/{ev['drinking']}  eating {caught['eating']}/{ev['eating']}  "
            f"false alarms {sum(fa.values()) / hrs:.1f}/h {dict((k, v) for k, v in fa.items() if v)}")


def ebdd(m):
    rows = [r for r in csv.DictReader(open(FOOD / "ebdd/manifest.csv", encoding="utf8")) if r["split"] == "test"]
    by = defaultdict(dict)
    for r in rows:
        by[r["video"]][round(float(r["t"]), 1)] = r["file"]
    eat_caught, eat_n, fa, hrs, kinds = 0, 0, 0, 0.0, defaultdict(int)
    for video in sorted(p.stem for p in EBDD.rglob("*.mp4") if p.stem.split("_", 1)[0] in
                        {"AKKAS", "EHSAN", "RIPON", "TASHRIF"}):
        cap = cv2.VideoCapture(str(next(EBDD.rglob(video + ".mp4"))))
        dur = cap.get(cv2.CAP_PROP_FRAME_COUNT) / (cap.get(cv2.CAP_PROP_FPS) or 30)
        crops = by.get(video, {})
        s = []
        for i in range(int(dur * 10)):
            t = round(i * 0.1, 1)
            hit = next((crops[k] for k in (t, round(t - 0.1, 1), round(t + 0.1, 1)) if k in crops), None)
            if hit:
                img = cv2.imread(str(FOOD / "ebdd" / hit), cv2.IMREAD_GRAYSCALE)
                s.append((t, True, *m.probs(img)))
            else:
                s.append((t, False, 0.0, 0.0))
        on = rule(s)
        if video.endswith("_EATING"):
            eat_n += 1
            eat_caught += any(k == "eating" for _, k in on)
            kinds["eating video: " + ("EATING" if any(k == "eating" for _, k in on) else
                                      ("only DRINKING" if on else "nothing"))] += 1
        else:
            fa += len(on)
            hrs += dur / 3600
    return f"EBDD test drivers: eating {eat_caught}/{eat_n} {dict(kinds)}; false alarms {fa} in {hrs * 60:.0f} min ({fa / hrs:.0f}/h)"


def coco(m):
    out = []
    for c in ("cup_bottle", "empty_hand", "food"):
        fs = sorted((FOOD / "coco/test" / c).glob("*.jpg"))
        if not fs:
            continue
        pred = []
        for f in fs:
            cup, food = m.probs(cv2.imread(str(f), cv2.IMREAD_GRAYSCALE))
            pred.append("food" if cup + food >= OBJ and food >= FOOD_T and food > cup
                        else ("cup_bottle" if cup + food >= OBJ else "empty_hand"))
        out.append(f"{c} {sum(p == c for p in pred)}/{len(fs)}")
    return "COCO val crops correct: " + ", ".join(out)


for path in sys.argv[1:]:
    m = Model(path)
    print(f"== {path}", flush=True)
    for f in (syndd, ebdd, coco):
        print("  " + f(m), flush=True)
