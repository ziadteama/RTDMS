"""Offline evaluation on licensed public footage. Persist timestamps and validity only."""

import argparse
import json
import re
import subprocess
from concurrent.futures import ProcessPoolExecutor

import cv2
import numpy as np
from texting_wide_data import CROP, OUT, SOURCE, records

from rtdms_distraction.config import FaceMeshConfig
from rtdms_distraction.facemesh import FaceMesh


def stream(v):
    file = SOURCE / v["file"]
    if file.stat().st_size != v["bytes"]:
        raise ValueError("source changed")
    cmd = [
        "ffmpeg",
        "-hide_banner",
        "-nostats",
        "-nostdin",
        "-xerror",
        "-threads",
        "4",
        "-i",
        str(file),
        "-filter_threads",
        "1",
        "-vf",
        "fps=5," + CROP + ",showinfo",
        "-fps_mode",
        "passthrough",
        "-an",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    result = subprocess.run(cmd, check=True, capture_output=True)
    times = np.array([float(s) for s in re.findall(rb"pts_time:([\d.]+)", result.stderr)])
    frames = np.frombuffer(result.stdout, np.uint8).reshape(-1, 192, 256)
    if not len(times) or len(times) != len(frames) or np.max(abs(np.diff(times) - 0.2)) > 1e-4:
        raise ValueError("bad replay clock")
    return times, frames


def valid(face):
    if face is None:
        return False
    xy = face.landmarks
    return bool(
        np.isfinite(xy).all()
        and (xy.min(0) > 1).all()
        and (xy.max(0) < [254, 190]).all()
        and np.ptp(xy[:, 0]) >= 12
    )


def process(job):
    split, i, v = job
    cv2.setNumThreads(1)
    path = OUT / f"{split}-mask-{i}.npz"
    if path.exists():
        with np.load(path) as saved:
            if saved["source"].item() != v["file"] or saved["backend"].item() != "litert":
                raise ValueError("split drift")
            return i, len(saved["valid"]), float(saved["valid"].mean())
    t, frames = stream(v)
    cfg = FaceMeshConfig(
        backend="dms_face",
        dms_face_backend="litert",
        search_region=[0.10, 0, 0.8, 0.8],
        search_tile=0.6,
    )
    cam = np.array([[256.0, 0, 128.0], [0, 256.0, 96.0], [0, 0, 1.0]])
    mesh = FaceMesh(cfg, 256, 192, cam)
    try:
        mask = np.asarray(
            [valid(mesh.process(x, float(s))) for s, x in zip(t, frames, strict=True)]
        )
    finally:
        mesh.close()
    with path.with_suffix(".part").open("wb") as f:
        np.savez(f, time=t, valid=mask, source=v["file"], backend="litert")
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
