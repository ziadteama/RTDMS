"""Val grid, one exclusive lock, then sealed test score. Cached scores only."""

import argparse
import hashlib
import json
import os
from pathlib import Path

import numpy as np
from texting_smooth import apply, model_digest
from texting_wide_data import BASE, OUT, records
from texting_wide_eval import evaluate

ALPHAS = (0.25, 0.5, 1.0)
HIGHS = (0.05, 0.1, 0.15, 0.2, 0.25, 0.35, 0.45, 0.55, 0.7, 0.8, 0.9)
DWELLS = (0.19, 0.39, 0.79, 1.19, 1.59, 1.99)
BACKEND = "litert"


def modeldir(name, root=None):
    root = OUT if root is None else root
    if name == "small":
        return Path(root)
    if name == "large":
        return Path(root) / "large"
    raise ValueError("model")


def manifest_sha(base=None):
    base = BASE if base is None else base
    return hashlib.sha256((Path(base) / "syndd" / "manifest.json").read_bytes()).hexdigest()


def exclusive(path, payload):
    flags = os.O_CREAT | os.O_EXCL | os.O_WRONLY
    fd = os.open(path, flags)
    with os.fdopen(fd, "w", encoding="utf-8") as handle:
        handle.write(json.dumps(payload, indent=2))


def load(split, name, root=None):
    root = OUT if root is None else root
    folder = modeldir(name, root)
    digest = model_digest(folder)
    videos = records(split, allow_test=split == "test")
    data = []
    for i, video in enumerate(videos):
        scored_path = folder / f"{split}-{i}-{digest[:16]}.npz"
        mask_path = Path(root) / f"{split}-mask-{i}.npz"
        with np.load(scored_path) as scored, np.load(mask_path) as mask:
            if mask["backend"].item() != BACKEND:
                raise ValueError("mask backend")
            if scored["source"].item() != video["file"] or mask["source"].item() != video["file"]:
                raise ValueError("source")
            if not np.array_equal(scored["t"], mask["time"]):
                raise ValueError("time")
            data.append(
                (
                    video,
                    scored["t"].copy(),
                    scored["p"].copy(),
                    mask["valid"] & scored["good"],
                )
            )
    return data


def grid(name, root=None):
    root = OUT if root is None else root
    data = load("val", name, root)
    rows = []
    for alpha in ALPHAS:
        smoothed = apply(data, alpha)
        for high in HIGHS:
            for dwell in DWELLS:
                row = evaluate("val", smoothed, high, dwell)
                row["alpha"] = alpha
                rows.append(row)
    path = modeldir(name, root) / "grid.json"
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return rows


def chosen(name, alpha, high, dwell, root=None):
    root = OUT if root is None else root
    if alpha not in ALPHAS or high not in HIGHS or dwell not in DWELLS:
        raise ValueError("not on grid")
    rows = json.loads((modeldir(name, root) / "grid.json").read_text(encoding="utf-8"))
    match = [
        row
        for row in rows
        if row["alpha"] == alpha and row["threshold"] == high and row["dwell"] == dwell
    ]
    if len(match) != 1:
        raise ValueError("grid row")
    return match[0]


def lock(name, alpha, high, dwell, root=None, base=None):
    root = OUT if root is None else root
    base = BASE if base is None else base
    chosen(name, alpha, high, dwell, root)
    digest = model_digest(modeldir(name, root))
    payload = dict(
        model=name,
        alpha=alpha,
        threshold=high,
        high=high,
        low=high * 0.6,
        dwell=dwell,
        sha256=digest,
        manifest_sha256=manifest_sha(base),
        backend=BACKEND,
    )
    exclusive(Path(root) / "lock.json", payload)
    return payload


def read_lock(name, root=None, base=None):
    root = OUT if root is None else root
    base = BASE if base is None else base
    saved = json.loads((Path(root) / "lock.json").read_text(encoding="utf-8"))
    digest = model_digest(modeldir(name, root))
    if (
        saved.get("model") != name
        or saved.get("backend") != BACKEND
        or saved.get("sha256") != digest
        or saved.get("manifest_sha256") != manifest_sha(base)
        or saved.get("alpha") not in ALPHAS
        or saved.get("threshold") not in HIGHS
        or saved.get("dwell") not in DWELLS
    ):
        raise ValueError("lock")
    return saved


class _PredictOut:
    """Scores land in modeldir; the single campaign lock stays at root."""

    def __init__(self, folder, root):
        self.folder = Path(folder)
        self.root = Path(root)

    def __truediv__(self, name):
        if name == "lock.json":
            return self.root / "lock.json"
        return self.folder / name


def predict(name, workers=4, root=None, base=None):
    root = OUT if root is None else root
    base = BASE if base is None else base
    read_lock(name, root, base)
    import texting_wide_eval as ev

    previous = ev.OUT
    ev.OUT = _PredictOut(modeldir(name, root), root)
    try:
        ev.run("test", "predict", workers)
    finally:
        ev.OUT = previous


def score(name, root=None, base=None):
    root = OUT if root is None else root
    base = BASE if base is None else base
    saved = read_lock(name, root, base)
    data = apply(load("test", name, root), saved["alpha"])
    row = evaluate("test", data, saved["threshold"], saved["dwell"])
    row["alpha"] = saved["alpha"]
    row["model"] = name
    row["sha256"] = saved["sha256"]
    exclusive(modeldir(name, root) / "test-final.json", row)
    return row


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest="cmd", required=True)
    grid_p = sub.add_parser("grid")
    grid_p.add_argument("--model", choices=["small", "large"], required=True)
    lock_p = sub.add_parser("lock")
    lock_p.add_argument("--model", choices=["small", "large"], required=True)
    lock_p.add_argument("--alpha", type=float, required=True)
    lock_p.add_argument("--high", type=float, required=True)
    lock_p.add_argument("--dwell", type=float, required=True)
    score_p = sub.add_parser("score")
    score_p.add_argument("--model", choices=["small", "large"], required=True)
    predict_p = sub.add_parser("predict")
    predict_p.add_argument("--model", choices=["small", "large"], required=True)
    predict_p.add_argument("--workers", type=int, default=4)
    args = parser.parse_args(argv)
    if args.cmd == "grid":
        return grid(args.model)
    if args.cmd == "lock":
        return lock(args.model, args.alpha, args.high, args.dwell)
    if args.cmd == "predict":
        return predict(args.model, args.workers)
    return score(args.model)


if __name__ == "__main__":
    main()
