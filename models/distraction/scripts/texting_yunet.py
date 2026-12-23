"""Offline YuNet face-availability proxy. Persist timestamps and validity only."""

import argparse
import hashlib
import io
import json
import zipfile
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from texting_wide_data import OUT, records
from texting_wide_masks import stream

BACKEND = "yunet"
DIGEST = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"
SCORE = 0.6
SIZE = (256, 192)


def detector():
    path = OUT / "yunet.onnx"
    if hashlib.sha256(path.read_bytes()).hexdigest() != DIGEST:
        raise ValueError("checksum")
    cv2.setNumThreads(1)
    return cv2.FaceDetectorYN.create(
        str(path),
        "",
        SIZE,
        SCORE,
        0.3,
        5000,
        cv2.dnn.DNN_BACKEND_OPENCV,
        cv2.dnn.DNN_TARGET_CPU,
    )


def valid(faces):
    if faces is None:
        return False
    faces = np.asarray(faces, dtype=np.float64)
    if faces.ndim != 2 or faces.shape != (1, 15) or not np.isfinite(faces).all():
        return False
    row = faces[0]
    if row[14] < SCORE:
        return False
    x, y, w, h = row[:4]
    if w <= 0 or h <= 0 or x < 0 or y < 0 or x + w > SIZE[0] or y + h > SIZE[1]:
        return False
    xy = row[4:14].reshape(5, 2)
    return bool((xy.min(0) > 1).all() and (xy.max(0) < [254, 190]).all() and np.ptp(xy[:, 0]) >= 12)


def dump(handle, time, mask, name):
    # NumPy 2.4 binds savez(file=...), so the NPZ field named file cannot be a kwarg.
    arrays = {
        "time": np.asarray(time),
        "valid": np.asarray(mask),
        "file": np.asarray(name),
        "backend": np.asarray(BACKEND),
    }
    with zipfile.ZipFile(handle, "w") as archive:
        for key, value in arrays.items():
            buf = io.BytesIO()
            np.lib.format.write_array(buf, value, allow_pickle=False)
            archive.writestr(f"{key}.npy", buf.getvalue())


def detect(net, grey):
    if grey.shape != (192, 256) or grey.dtype != np.uint8:
        return None
    _, faces = net.detect(cv2.cvtColor(grey, cv2.COLOR_GRAY2BGR))
    return faces


def process(job):
    split, i, v = job
    cv2.setNumThreads(1)
    path = OUT / f"{split}-mask-{i}.npz"
    if path.exists():
        with np.load(path) as saved:
            if saved["file"].item() != v["file"]:
                raise ValueError("split drift")
            if saved["backend"].item() != BACKEND:
                raise ValueError("backend mismatch")
            return i, len(saved["valid"]), float(saved["valid"].mean())
    t, frames = stream(v)
    net = detector()
    mask = np.asarray([valid(detect(net, x)) for x in frames])
    with path.with_suffix(".part").open("wb") as f:
        dump(f, t, mask, v["file"])
    path.with_suffix(".part").replace(path)
    return i, len(mask), float(mask.mean())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["val", "test"])
    parser.add_argument("--workers", type=int, default=3)
    parser.add_argument("--limit", type=int)
    args = parser.parse_args()
    if args.split == "test":
        lock = json.loads((OUT / "lock.json").read_text())
        if not lock.get("sha256"):
            raise ValueError("no frozen weights")
    videos = records(args.split, allow_test=True)[: args.limit]
    jobs = [(args.split, i, v) for i, v in enumerate(videos)]
    with ProcessPoolExecutor(args.workers) as pool:
        for record in pool.map(process, jobs):
            print(record, flush=True)


if __name__ == "__main__":
    main()
