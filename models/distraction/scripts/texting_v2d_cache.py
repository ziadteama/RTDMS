"""Cache det_v2d (shipped YOLO26n phone detector) max phone score at the grip-v1 5 Hz ticks.

Same driver-side crop, clean mask and frame clock as texting_phone_replay (which produced the
grip-v1 phone scores). Only SynDD records('val') is read. Resumable per video.

  python scripts/texting_v2d_cache.py [--backend auto|pt|onnx] [--limit N]
"""

import argparse
import json
import time
from pathlib import Path

import cv2
import numpy as np
from texting_grip import ROOT as GRIP
from texting_phone_replay import Decode, sha256
from texting_wide_data import OUT, records

from rtdms_distraction.config import DetectorConfig
from rtdms_distraction.detector import make_detector

HERE = Path(__file__).resolve().parents[1]
PT = HERE / "models/det_v2d_ir_512.pt"
ONNX = HERE / "models/det_v2d_ir_512.onnx"
CACHE = OUT / "v2d-v1"
FLOOR, SIZE, TOL = 0.01, 512, 0.02
CLASSES = {"phone": "phone", "drink": "drink", "food": "food"}


def onnx_detector():
    cfg = DetectorConfig(
        backend="onnx", weights=str(ONNX), imgsz=SIZE, num_threads=4, class_map=dict(CLASSES),
        conf=dict.fromkeys(CLASSES, FLOOR),
    )
    return make_detector(cfg)


def score_onnx(det, frames):
    """Max phone score per gray frame via the shipped decode path (letterbox + NMS)."""
    out = np.zeros(len(frames), np.float32)
    for i, f in enumerate(frames):
        s = [d.conf for d in det.detect(cv2.cvtColor(f, cv2.COLOR_GRAY2BGR)) if d.cls == "phone"]
        out[i] = max(s, default=0.0)
    return out


def load_pt():
    from ultralytics import YOLO

    model = YOLO(str(PT))
    names = {v: k for k, v in model.names.items()}
    return model, names["phone"]


def score_pt(model, phone_id, frames, batch=32):
    out = np.zeros(len(frames), np.float32)
    for a in range(0, len(frames), batch):
        imgs = [cv2.cvtColor(f, cv2.COLOR_GRAY2BGR) for f in frames[a : a + batch]]
        res = model.predict(imgs, imgsz=SIZE, conf=FLOOR, iou=0.5, rect=False, verbose=False,
                            classes=[phone_id], device=0)
        for k, r in enumerate(res):
            c = r.boxes.conf.cpu().numpy() if r.boxes is not None and len(r.boxes) else []
            out[a + k] = max(map(float, c), default=0.0)
    return out


def max_diff(a, b):
    return float(np.max(np.abs(np.asarray(a, float) - np.asarray(b, float))))


def parity_frames(n=50, per=10):
    """n frames spread over several val videos (early ticks decoded, every k-th kept)."""
    out, vids = [], records("val")
    for v in vids[:: max(1, len(vids) // (n // per))][: n // per]:
        got = []
        for chunk in Decode(v, 32):
            got.extend(chunk)
            if len(got) >= 32 * 8:
                break
        step = max(1, len(got) // per)
        out.extend(got[::step][:per])
    return out[:n]


def check_parity(n=50):
    frames = parity_frames(n)
    det, (model, pid) = onnx_detector(), load_pt()
    a, b = score_onnx(det, frames), score_pt(model, pid, frames)
    return dict(n=len(frames), max_abs_diff=max_diff(a, b), onnx_max=float(a.max()),
                pt_max=float(b.max()), ok=max_diff(a, b) < TOL)


def grip(i, v):
    with np.load(GRIP / f"val-{i}.npz") as z:
        if z["source"].item() != v["file"]:
            raise ValueError("source drift")
        return np.asarray(z["t"]).copy()


def check_alignment(t, expect):
    if not np.array_equal(np.asarray(t), np.asarray(expect)):
        raise ValueError("t differs from grip-v1")


def done(path, v, t, backend, digest):
    if not path.exists():
        return False
    with np.load(path) as z:
        ok = (z["source"].item() == v["file"] and np.array_equal(z["t"], t)
              and z["backend"].item() == backend and z["weights"].item() == digest
              and z["p"].shape == t.shape)
    if not ok:
        raise ValueError("cache drift " + path.name)
    return True


def run(backend, limit=None, start=0, step=1):
    CACHE.mkdir(parents=True, exist_ok=True)
    cv2.setNumThreads(1)
    pt, onnx = (load_pt() if backend == "pt" else None), None
    if backend == "onnx":
        onnx = onnx_detector()
    digest = sha256(PT if backend == "pt" else ONNX)
    vids = records("val")[:limit]
    for i, v in enumerate(vids):
        if i < start or (i - start) % step:
            continue
        t, path, t0 = grip(i, v), CACHE / f"val-{i}.npz", time.perf_counter()
        if done(path, v, t, backend, digest):
            print("skip", i, flush=True)
            continue
        dec, ps = Decode(v, 32), []
        for chunk in dec:
            ps.append(score_pt(*pt, chunk) if pt else score_onnx(onnx, chunk))
        check_alignment(dec.t, t)
        p = np.concatenate(ps)
        part = path.with_suffix(".part")
        with part.open("wb") as f:
            np.savez(f, t=t, p=p, source=v["file"], backend=backend, weights=digest)
        part.replace(path)
        print(i, len(t), f"{time.perf_counter() - t0:.0f}s", flush=True)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--backend", choices=("auto", "pt", "onnx"), default="auto")
    ap.add_argument("--limit", type=int)
    ap.add_argument("--start", type=int, default=0)
    ap.add_argument("--step", type=int, default=1)
    args = ap.parse_args()
    CACHE.mkdir(parents=True, exist_ok=True)
    backend = args.backend
    if backend == "auto":
        par = check_parity()
        (CACHE / "parity.json").write_text(json.dumps(par, indent=2))
        print(par, flush=True)
        backend = "pt" if par["ok"] else "onnx"
    run(backend, args.limit, args.start, args.step)


if __name__ == "__main__":
    main()
