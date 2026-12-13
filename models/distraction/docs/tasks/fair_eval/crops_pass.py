"""Action v2 on the saved crops of every clip (SynDD val/test, 3MDAD test, DAD test), with the Pi's
INT8 NCNN models and preprocessing (scripts/hybrid.py Ncnn: resize, 1-99 % stretch, gray x3).

Crops: action_v1/data/crops/<ds>/... listed in action_v1/data/v2/<ds>.csv (2.5 fps, face mesh
geometry of extract.py = hybrid.crops). These are the only frames left for 3MDAD and DAD.
Output: D:/rtdms-data/fair_eval/crops/<ds>_<split>.npz with act (N, 7 in hybrid CLASSES order,
raw softmax), ear_r, ear_l, lap (phone_in_hand probs), and ms per crop.

python crops_pass.py
"""
from __future__ import annotations

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
import common as C  # noqa: E402

OUT = C.CACHE / "crops"
SETS = [("syndd", "test"), ("syndd", "val"), ("3mdad", "test"), ("dad", "test")]


def run(job):
    ds, split = job
    import cv2
    from hybrid import Ncnn
    from hybrid_alerts import CLASSES

    out = OUT / f"{ds}_{split}.npz"
    if out.is_file():
        return f"{out.name} cached"
    d = C.DIST / "models/action_v2"
    act = Ncnn(d / "action_n224_int8_ncnn_model", CLASSES, 2)
    ear = Ncnn(d / "phone_ear_n128_int8_ncnn_model", ["phone_in_hand"], 2)
    lap = Ncnn(d / "phone_lap_n128_int8_ncnn_model", ["phone_in_hand"], 2)
    rows = C.rows_v2(ds, split)
    res = {k: [] for k in ("act", "ear_r", "ear_l", "lap")}
    ms = {k: 0.0 for k in res}
    root = C.A / "data"

    def load(p):
        return cv2.imread(str(root / p), cv2.IMREAD_GRAYSCALE)
    for r in rows:
        for key, col, net in (("act", "up", act), ("ear_r", "ear_r", ear), ("ear_l", "ear_l", ear),
                              ("lap", "lap", lap)):
            img = load(r[col])
            t0 = time.perf_counter()
            p = net(img) if img is not None and img.size else np.full(7 if key == "act" else 1, np.nan)
            ms[key] += (time.perf_counter() - t0) * 1000
            res[key].append(np.asarray(p, np.float32) if key == "act" else float(p[0]))
    n = max(1, len(rows))
    OUT.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(out, clip=np.array([r["clip"] for r in rows]),
                        t=np.array([float(r["t"]) for r in rows]),
                        lip=np.array([float(r["lip"]) for r in rows]),
                        act=np.array(res["act"], np.float32), ear_r=np.array(res["ear_r"], np.float32),
                        ear_l=np.array(res["ear_l"], np.float32), lap=np.array(res["lap"], np.float32),
                        ms=np.array([ms[k] / n for k in ("act", "ear_r", "ear_l", "lap")]))
    return f"{out.name} {len(rows)} rows"


if __name__ == "__main__":
    with ProcessPoolExecutor(len(SETS)) as ex:
        for m in ex.map(run, SETS):
            print(time.strftime("%H:%M:%S"), m, flush=True)
