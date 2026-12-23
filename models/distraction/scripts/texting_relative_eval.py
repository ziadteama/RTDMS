"""Val-only relative phone ablation. Combiners never see labels."""

import argparse
import json
from pathlib import Path

import numpy as np
from texting_phone_eval import combine
from texting_select import load
from texting_wide_data import OUT
from texting_wide_eval import evaluate

SPLIT = "val"
MODEL = "large"
HIGHS = (0.25, 0.45)
DWELLS = (0.39, 0.79)
SCALE = 0.15
PHONE_CUT = 0.15
EAR_DY = 0.1
EAR_DX = 1.25
EAR_FACTOR = 0.1
SUPPORT_FLOOR = 0.25
ACTION_TOL = 0.001
NAMES = ("action", "gated", "relative", "support")
KEYS = ("source", "t", "p", "q", "dy", "dx", "valid", "sha")


def _same_shape(*arrays):
    arrays = [np.asarray(a) for a in arrays]
    if any(a.shape != arrays[0].shape for a in arrays[1:]):
        raise ValueError("shape")
    return arrays


def relative(p, q, dy, dx):
    """Gated score; *0.1 if phone near ear. No labels."""
    p, q, dy, dx = _same_shape(p, q, dy, dx)
    score = combine(p, q, SCALE)
    near = (dy < EAR_DY) & (dx < EAR_DX) & (q >= PHONE_CUT)
    return np.where(near, score * EAR_FACTOR, score)


def support(p, q, dy):
    """Low-phone support: gated if q>=.15 and dy>=.1, else p*.25. No labels."""
    p, q, dy = _same_shape(p, q, dy)
    low = (q >= PHONE_CUT) & (dy >= EAR_DY)
    return np.where(low, combine(p, q, SCALE), np.asarray(p, dtype=float) * SUPPORT_FLOOR)


def export_sha(root):
    path = Path(root) / "phone-head" / "export.json"
    return json.loads(path.read_text(encoding="utf-8"))["sha256"]


def _read_shard(path):
    with np.load(path) as shard:
        if any(key not in shard for key in KEYS):
            raise ValueError("keys")
        return dict(
            source=shard["source"].item(),
            t=np.asarray(shard["t"]),
            p=np.asarray(shard["p"], dtype=float),
            q=np.asarray(shard["q"], dtype=float),
            dy=np.asarray(shard["dy"], dtype=float),
            dx=np.asarray(shard["dx"], dtype=float),
            valid=np.asarray(shard["valid"]),
            sha=shard["sha"].item(),
        )


def _check_shard(row, video, t, p, digest):
    t = np.asarray(t)
    p = np.asarray(p, dtype=float)
    if row["sha"] != digest:
        raise ValueError("sha")
    if row["source"] != video["file"]:
        raise ValueError("source")
    if row["t"].shape != t.shape or not np.array_equal(row["t"], t):
        raise ValueError("clock")
    n = len(t)
    shapes = (row["p"], row["q"], row["dy"], row["dx"], row["valid"], p)
    if any(a.shape != (n,) for a in shapes):
        raise ValueError("shape")
    if not np.allclose(row["p"], p, atol=ACTION_TOL, rtol=0):
        raise ValueError("action")
    if not all(np.isfinite(row[k]).all() for k in ("p", "q", "dy", "dx")):
        raise ValueError("finite")


def load_relative(data, root=None):
    root = OUT if root is None else root
    digest = export_sha(root)
    folder = Path(root) / "relative-v1"
    shards = []
    mismatch = 0
    for i, (video, t, p, valid) in enumerate(data):
        row = _read_shard(folder / f"{SPLIT}-{i}.npz")
        _check_shard(row, video, t, p, digest)
        orig = np.asarray(valid, dtype=bool)
        shard_ok = np.asarray(row["valid"], dtype=bool)
        mismatch += int(np.count_nonzero(orig != shard_ok))
        shards.append(
            dict(q=row["q"].copy(), dy=row["dy"].copy(), dx=row["dx"].copy(), valid=shard_ok.copy())
        )
    return shards, mismatch


def matched(data, shards):
    out = []
    for (video, t, p, valid), shard in zip(data, shards, strict=True):
        mask = np.asarray(valid, dtype=bool) & shard["valid"]
        out.append((video, np.asarray(t), np.asarray(p, dtype=float), mask))
    return out


def scores_for(name, data, shards):
    rows = []
    for (video, t, p, valid), shard in zip(data, shards, strict=True):
        if name == "action":
            score = np.asarray(p, dtype=float)
        elif name == "gated":
            score = combine(p, shard["q"], SCALE)
        elif name == "relative":
            score = relative(p, shard["q"], shard["dy"], shard["dx"])
        elif name == "support":
            score = support(p, shard["q"], shard["dy"])
        else:
            raise ValueError("name")
        rows.append((video, t, score, valid))
    return rows


def search(data, shards):
    base = matched(data, shards)
    rows = []
    for name in NAMES:
        scored = scores_for(name, base, shards)
        for high in HIGHS:
            for dwell in DWELLS:
                row = evaluate(SPLIT, scored, high, dwell)
                row["name"] = name
                row["high"] = high
                row["dwell"] = dwell
                rows.append(row)
    return rows


def run(root=None):
    root = OUT if root is None else root
    data = load(SPLIT, MODEL, root)
    shards, mismatch = load_relative(data, root)
    print(mismatch)
    rows = search(data, shards)
    path = Path(root) / "relative-v1" / "metrics.json"
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return dict(split=SPLIT, model=MODEL, mismatch=mismatch, rows=rows)


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    return run()


if __name__ == "__main__":
    main()
