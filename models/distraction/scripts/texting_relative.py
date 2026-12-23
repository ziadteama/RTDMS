"""Validation-only relative phone location on original timelines. Persist offsets and scores."""

import argparse
import hashlib
import json
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from texting_phone_compare import make_session
from texting_wide_data import OUT, clean, records
from texting_wide_masks import stream, valid

from rtdms_distraction.config import FaceMeshConfig
from rtdms_distraction.facemesh import FaceMesh
from rtdms_distraction.texting_phone import scores

ROOT = OUT / "phone-head"
DEST = OUT / "relative-v1"
BATCH = 24
STRIDE = 8
WORKERS = 4
HEAT = (1, 24, 32)
DRIFT = 0.001
CAM = np.array([[256.0, 0, 128.0], [0, 256.0, 96.0], [0, 0, 1.0]])


def digest():
    report = json.loads((ROOT / "export.json").read_text(encoding="utf-8"))
    sha = str(report["sha256"])
    actual = hashlib.sha256((ROOT / "joint.onnx").read_bytes()).hexdigest()
    if actual != sha:
        raise ValueError("digest")
    return sha


def peaks(heat):
    heat = np.asarray(heat)
    if heat.ndim != 4 or tuple(heat.shape[1:]) != HEAT:
        raise ValueError("shape")
    if not np.isfinite(heat).all():
        raise ValueError("nonfinite")
    idx = np.argmax(heat[:, 0].reshape(len(heat), -1), axis=1)
    iy, ix = np.divmod(idx, HEAT[2])
    return ix.astype(np.float64) * STRIDE, iy.astype(np.float64) * STRIDE


def geometry(face):
    if not valid(face):
        return False, 0.0, 0.0, 0.0, 0.0
    xy = np.asarray(face.landmarks, dtype=float)
    lo, hi = xy.min(0), xy.max(0)
    width = float(hi[0] - lo[0])
    height = float(hi[1] - lo[1])
    if width <= 0 or height <= 0:
        return False, 0.0, 0.0, 0.0, 0.0
    return True, float(hi[1]), height, float((lo[0] + hi[0]) / 2), width


def offset(ok, max_y, height, center_x, width, peak_x, peak_y):
    if not ok:
        return 0.0, 0.0
    return (peak_y - max_y) / height, abs(peak_x - center_x) / width


def mesh():
    cfg = FaceMeshConfig(
        backend="dms_face",
        dms_face_backend="litert",
        search_region=[0.10, 0, 0.8, 0.8],
        search_tile=0.6,
    )
    return FaceMesh(cfg, 256, 192, CAM)


def infer(net, frames):
    pieces = []
    heats = []
    for j in range(0, len(frames), BATCH):
        x = (clean(frames[j : j + BATCH].copy()).astype(np.float32) / 255 - 0.45) / 0.225
        out = net.run(None, {"grey": x[:, None]})
        pieces.append(scores(out))
        heats.append(np.asarray(out[1]))
    p, q = (np.concatenate(z) for z in zip(*pieces, strict=True))
    return p, q, np.concatenate(heats)


def cache_path(i, sha):
    return ROOT / f"val-{i}-{sha[:16]}.npz"


def check_cache(i, video, t, p, q, sha):
    path = cache_path(i, sha)
    if not path.exists():
        raise ValueError("cache")
    with np.load(path) as saved:
        if (
            saved["sha"].item() != sha
            or saved["source"].item() != video["file"]
            or not np.array_equal(saved["t"], t)
        ):
            raise ValueError("cache drift")
        dp = float(np.max(abs(saved["p"] - p)))
        dq = float(np.max(abs(saved["q"] - q)))
        if dp >= DRIFT or dq >= DRIFT:
            raise ValueError("score drift")


def load_saved(path, video, sha):
    with np.load(path) as saved:
        if saved["source"].item() != video["file"] or saved["sha"].item() != sha:
            raise ValueError("split drift")
        t = np.asarray(saved["t"]).copy()
        p = np.asarray(saved["p"]).copy()
        q = np.asarray(saved["q"]).copy()
        n = len(t)
        if saved["valid"].shape != (n,) or saved["dy"].shape != (n,) or saved["dx"].shape != (n,):
            raise ValueError("shape")
        return t, p, q, n, float(np.asarray(saved["valid"]).mean())


def process(job):
    i, video, sha = job
    cv2.setNumThreads(1)
    path = DEST / f"val-{i}.npz"
    DEST.mkdir(parents=True, exist_ok=True)
    if path.exists():
        t, p, q, n, rate = load_saved(path, video, sha)
        check_cache(i, video, t, p, q, sha)
        return i, n, rate
    t, frames = stream(video)
    tracker = mesh()
    try:
        geom = [geometry(tracker.process(x, float(s))) for s, x in zip(t, frames, strict=True)]
    finally:
        tracker.close()
    net = make_session(ROOT / "joint.onnx")
    p, q, heat = infer(net, frames)
    del frames
    peak_x, peak_y = peaks(heat)
    ok = np.asarray([row[0] for row in geom], dtype=bool)
    dy = np.zeros(len(t), dtype=np.float64)
    dx = np.zeros(len(t), dtype=np.float64)
    for k, row in enumerate(geom):
        dy[k], dx[k] = offset(*row, float(peak_x[k]), float(peak_y[k]))
    check_cache(i, video, t, p, q, sha)
    with path.with_suffix(".part").open("wb") as f:
        np.savez(f, t=t, source=video["file"], valid=ok, dy=dy, dx=dx, p=p, q=q, sha=sha)
    path.with_suffix(".part").replace(path)
    return i, len(t), float(ok.mean())


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=WORKERS)
    args = parser.parse_args(argv)
    if args.workers < 1:
        raise ValueError("workers")
    sha = digest()
    videos = records("val")
    jobs = [(i, video, sha) for i, video in enumerate(videos)]
    with ProcessPoolExecutor(args.workers) as pool:
        for record in pool.map(process, jobs):
            print(record, flush=True)


if __name__ == "__main__":
    main()
