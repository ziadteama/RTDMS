"""Val-only paired CPU ONNX check of mined vs base. No test split."""

import argparse
import hashlib
import json
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from texting_select import load
from texting_wide_data import OUT, records
from texting_wide_eval import evaluate, predict
from texting_wide_masks import stream

SPLIT = "val"
MODEL = "large"
NAMES = ("base", "mined")
HIGHS = (0.15, 0.25, 0.35, 0.45, 0.55, 0.7, 0.85)
DWELLS = (0.39, 0.79, 1.19, 1.59)
CHUNK = 24
KEYS = ("source", "t", "base", "mined", "base_sha", "mined_sha")
_LOCAL = threading.local()


def folder(root=None):
    return Path(OUT if root is None else root) / "mined-v1"


def digest(name, root=None):
    path = folder(root) / name / "mirror.onnx"
    sha = hashlib.sha256(path.read_bytes()).hexdigest()
    saved = json.loads((path.parent / "export.json").read_text(encoding="utf-8"))["sha256"]
    if sha != saved:
        raise ValueError("model drift")
    return sha


def session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def nets(root, shas):
    key = (str(Path(root).resolve()), shas["base"], shas["mined"])
    if getattr(_LOCAL, "key", None) != key:
        _LOCAL.nets = {name: session(folder(root) / name / "mirror.onnx") for name in NAMES}
        _LOCAL.key = key
    return _LOCAL.nets


def scores(net, frames):
    if not len(frames):
        return np.zeros(0, dtype=float)
    return np.concatenate(
        [predict(net, frames[k : k + CHUNK]) for k in range(0, len(frames), CHUNK)]
    )


def cache_path(i, root=None):
    return folder(root) / f"{SPLIT}-{i}.npz"


def read_cache(path, video, t, shas):
    with np.load(path) as saved:
        if any(key not in saved for key in KEYS):
            raise ValueError("keys")
        source = saved["source"].item()
        clock = np.asarray(saved["t"])
        base = np.asarray(saved["base"], dtype=float)
        mined = np.asarray(saved["mined"], dtype=float)
        base_sha = saved["base_sha"].item()
        mined_sha = saved["mined_sha"].item()
    t = np.asarray(t)
    if source != video["file"]:
        raise ValueError("source")
    if clock.shape != t.shape or not np.array_equal(clock, t):
        raise ValueError("clock")
    if base_sha != shas["base"] or mined_sha != shas["mined"]:
        raise ValueError("digest")
    n = len(t)
    if base.shape != (n,) or mined.shape != (n,):
        raise ValueError("shape")
    if not (np.isfinite(base).all() and np.isfinite(mined).all()):
        raise ValueError("finite")
    return base.copy(), mined.copy()


def write_cache(path, video, t, base, mined, shas):
    with path.with_suffix(".part").open("wb") as handle:
        np.savez(
            handle,
            source=video["file"],
            t=t,
            base=base,
            mined=mined,
            base_sha=shas["base"],
            mined_sha=shas["mined"],
        )
    path.with_suffix(".part").replace(path)


def process(job):
    i, video, t, valid, shas, root = job
    path = cache_path(i, root)
    t = np.asarray(t)
    valid = np.asarray(valid, dtype=bool)
    if path.exists():
        base, mined = read_cache(path, video, t, shas)
        print("cached", i, flush=True)
        return video, t, base, mined, valid
    clock, frames = stream(video)
    if clock.shape != t.shape or not np.array_equal(clock, t):
        raise ValueError("clock")
    models = nets(root, shas)
    base = scores(models["base"], frames)
    mined = scores(models["mined"], frames)
    if base.shape != t.shape or mined.shape != t.shape:
        raise ValueError("shape")
    write_cache(path, video, t, base, mined, shas)
    print("scored", i, flush=True)
    return video, t, base, mined, valid


def pack(rows, name):
    out = []
    for video, t, base, mined, valid in rows:
        score = base if name == "base" else mined
        out.append((video, t, score, valid))
    return out


def search(rows):
    results = []
    for name in NAMES:
        data = pack(rows, name)
        for high in HIGHS:
            for dwell in DWELLS:
                row = evaluate(SPLIT, data, high, dwell)
                row["model"] = name
                results.append(row)
    return results


def run(workers=4, root=None):
    root = OUT if root is None else root
    cv2.setNumThreads(1)
    shas = {name: digest(name, root) for name in NAMES}
    videos = records(SPLIT)
    data = load(SPLIT, MODEL, root)
    if len(videos) != len(data):
        raise ValueError("count")
    jobs = []
    for i, (video, row) in enumerate(zip(videos, data, strict=True)):
        loaded, t, _p, valid = row
        if loaded["file"] != video["file"]:
            raise ValueError("source")
        jobs.append((i, video, t, valid, shas, root))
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
