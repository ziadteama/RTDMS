"""Val-only CPU ONNX check of the negative-v1 model. No test split."""

import argparse
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from texting_mined_eval import scores, session
from texting_select import load
from texting_wide_data import OUT, records
from texting_wide_eval import evaluate
from texting_wide_masks import stream

SPLIT = "val"
MODEL = "large"
NAME = "negative"
HIGHS = (0.15, 0.25, 0.35, 0.45, 0.55, 0.7, 0.85)
DWELLS = (0.39, 0.79, 1.19, 1.59)
KEYS = ("source", "t", "p", "sha")
_LOCAL = threading.local()


def folder(root=None):
    return Path(OUT if root is None else root) / "negative-v1"


def digest(root=None):
    path = folder(root) / NAME / "mirror.onnx"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    saved = json.loads((path.parent / "export.json").read_text(encoding="utf-8"))["sha256"]
    if sha != saved:
        raise ValueError("model drift")
    return sha


def net(root, sha):
    key = (str(Path(root).resolve()), sha)
    if getattr(_LOCAL, "key", None) != key:
        _LOCAL.net = session(folder(root) / NAME / "mirror.onnx")
        _LOCAL.key = key
    return _LOCAL.net


def cache_path(i, root=None):
    return folder(root) / f"{SPLIT}-{i}.npz"


def read_cache(path, video, t, sha):
    with np.load(path) as saved:
        if any(key not in saved for key in KEYS):
            raise ValueError("keys")
        source = saved["source"].item()
        clock = np.asarray(saved["t"])
        p = np.asarray(saved["p"], dtype=float)
        cached_sha = saved["sha"].item()
    t = np.asarray(t)
    if source != video["file"]:
        raise ValueError("source")
    if clock.shape != t.shape or not np.array_equal(clock, t):
        raise ValueError("clock")
    if cached_sha != sha:
        raise ValueError("digest")
    if p.shape != (len(t),):
        raise ValueError("shape")
    if not np.isfinite(p).all():
        raise ValueError("finite")
    return p.copy()


def write_cache(path, video, t, p, sha):
    with path.with_suffix(".part").open("wb") as handle:
        np.savez(handle, source=video["file"], t=t, p=p, sha=sha)
    path.with_suffix(".part").replace(path)


def process(job):
    i, video, t, valid, sha, root = job
    path = cache_path(i, root)
    t = np.asarray(t)
    valid = np.asarray(valid, dtype=bool)
    if path.exists():
        p = read_cache(path, video, t, sha)
        print("cached", i, flush=True)
        return video, t, p, valid
    clock, frames = stream(video)
    if clock.shape != t.shape or not np.array_equal(clock, t):
        raise ValueError("clock")
    p = scores(net(root, sha), frames)
    if p.shape != t.shape:
        raise ValueError("shape")
    write_cache(path, video, t, p, sha)
    print("scored", i, flush=True)
    return video, t, p, valid


def search(rows):
    results = []
    data = [(video, t, p, valid) for video, t, p, valid in rows]
    for high in HIGHS:
        for dwell in DWELLS:
            row = evaluate(SPLIT, data, high, dwell)
            row["model"] = NAME
            results.append(row)
    return results


def run(workers=4, root=None):
    root = OUT if root is None else root
    cv2.setNumThreads(1)
    sha = digest(root)
    videos = records(SPLIT)
    data = load(SPLIT, MODEL, root)
    if len(videos) != len(data):
        raise ValueError("count")
    jobs = []
    for i, (video, row) in enumerate(zip(videos, data, strict=True)):
        loaded, t, _p, valid = row
        if loaded["file"] != video["file"]:
            raise ValueError("source")
        jobs.append((i, video, t, valid, sha, root))
    folder(root).mkdir(parents=True, exist_ok=True)
    with ThreadPoolExecutor(workers) as pool:
        scored = list(pool.map(process, jobs))
    results = search(scored)
    path = folder(root) / "metrics.json"
    path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    return results


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    return run(args.workers)


if __name__ == "__main__":
    main()
