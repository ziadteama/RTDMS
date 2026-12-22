"""Body pose or face mesh of every 10 fps video, saved once so experiments are quick.

    python signals.py pose --workers 14     (needs ncnn; same pose class as the Pi)
    python signals.py mesh --workers 14     (needs mediapipe; same landmarker file as the Pi)

Data stays outside git: D:/rtdms-data/eating-2026-12/{v10,feat}.
"""

from __future__ import annotations

import argparse
import os
import sys
from multiprocessing import Pool
from pathlib import Path

import cv2
import numpy as np

DIST = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(DIST / "src"))
ROOT = Path(os.environ.get("EATING_DATA", "D:/rtdms-data/eating-2026-12"))
MAX_PEOPLE = 4


def frames(path: Path):
    cap = cv2.VideoCapture(str(path))
    limit = int(os.environ.get("EATING_LIMIT", 0))  # quick checks only
    n = 0
    while True:
        ok, frame = cap.read()
        if not ok or (limit and n >= limit):
            return
        n += 1
        # Drive&Act is far darker than our camera, which sets its own exposure.
        if path.name.startswith("dna"):
            hi = np.percentile(frame[::8, ::8], 99)
            if 4 < hi < 200:
                frame = cv2.convertScaleAbs(frame, alpha=min(6.0, 200 / hi))
        yield frame


def pose(path: Path) -> dict:
    from rtdms_distraction.config import PoseConfig
    from rtdms_distraction.pose import PoseEstimator

    est = PoseEstimator(PoseConfig(weights="models/yolo26n_pose_320_ncnn_model", num_threads=1))
    rows = []
    for frame in frames(path):
        people = sorted(est.detect(frame), key=lambda p: -p.score)[:MAX_PEOPLE]
        row = np.full((MAX_PEOPLE, 56), np.nan, np.float32)
        for i, p in enumerate(people):
            row[i] = [p.box.x1, p.box.y1, p.box.x2, p.box.y2, p.score, *p.kpts.reshape(-1)]
        rows.append(row)
    return {"people": np.stack(rows).astype(np.float32)}


def driver_square(path: Path) -> tuple[int, int, int]:
    """Fixed square around the driver's head from the saved pose. SynDD frames the whole cabin, so
    the mesh misses most faces at full width; the Pi runs it on a driver view."""
    people = np.load(ROOT / "feat" / f"{path.stem}.pose.npz")["people"]
    best = people[:, 0]
    size = np.hypot(best[:, 8] - best[:, 11], best[:, 9] - best[:, 12])  # eye to eye
    good = np.isfinite(size) & (best[:, 7] > 0.5)
    x, y, s = (float(np.median(v[good])) for v in (best[:, 5], best[:, 6], size))
    side = int(max(360, 16 * s))
    return int(x - side / 2), int(y - 0.45 * side), side


def mesh(path: Path) -> dict:
    import mediapipe as mp
    from mediapipe.tasks import python as mp_python
    from mediapipe.tasks.python import vision

    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mp_python.BaseOptions(
            model_asset_path=str(DIST.parent / "face/models/face_landmarker.task")),
        running_mode=vision.RunningMode.VIDEO, num_faces=1, output_face_blendshapes=True))
    pts, shapes = [], []
    x0, y0, side = driver_square(path)
    pad = side
    for i, frame in enumerate(frames(path)):
        frame = cv2.copyMakeBorder(frame, pad, pad, pad, pad, cv2.BORDER_CONSTANT)
        frame = frame[y0 + pad:y0 + pad + side, x0 + pad:x0 + pad + side].copy()
        h, w = frame.shape[:2]
        res = lm.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB,
                                           data=cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)), i * 100)
        if res.face_landmarks:
            pts.append([(p.x * w + x0, p.y * h + y0) for p in res.face_landmarks[0]])
            shapes.append([c.score for c in res.face_blendshapes[0]])
        else:
            pts.append(np.full((478, 2), np.nan))
            shapes.append(np.full(52, np.nan))
    return {"lm": np.asarray(pts, np.float16), "shape": np.asarray(shapes, np.float16)}


def run(job) -> str:
    mode, path = job
    cv2.setNumThreads(1)
    out = ROOT / "feat" / f"{path.stem}{'.test' if 'EATING_LIMIT' in os.environ else ''}.{mode}.npz"
    if out.exists():
        return f"skip {out.name}"
    data = {"pose": pose, "mesh": mesh}[mode](path)
    tmp = out.with_suffix(".tmp.npz")
    np.savez_compressed(tmp, **data)
    os.replace(tmp, out)
    first = next(iter(data.values()))
    seen = np.isfinite(first.reshape(len(first), -1)).any(1).mean()
    return f"{out.name} frames={len(first)} seen={seen:.2f}"


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("mode", choices=("pose", "mesh"))
    ap.add_argument("--workers", type=int, default=12)
    ap.add_argument("--match", default="")
    args = ap.parse_args()
    todo = [(args.mode, p) for p in sorted((ROOT / "v10").glob("*.mp4"))
            if args.match in p.name and ".tmp" not in p.name]
    with Pool(args.workers) as pool:
        for line in pool.imap_unordered(run, todo):
            print(line, flush=True)
