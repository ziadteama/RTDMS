"""Val-only phone-gated texting scores. Combiner never sees labels."""

import argparse
import json
from pathlib import Path

import numpy as np
from texting_raw import targets
from texting_select import load
from texting_wide_data import OUT
from texting_wide_eval import evaluate

SCALES = (0.05, 0.15, 0.3, 0.5, 0.7)
HIGHS = (0.1, 0.15, 0.25, 0.35, 0.45)
DWELLS = (0.39, 0.79, 1.19)
BASE_HIGH = 0.25
BASE_DWELL = 0.39
PHONE_CUT = 0.15
SPLIT = "val"
MODEL = "large"


def combine(p, phone, scale):
    """p_action * min(1, phone/scale). No labels, no valid rewrite."""
    if scale <= 0:
        raise ValueError("scale")
    p = np.asarray(p, dtype=float)
    phone = np.asarray(phone, dtype=float)
    if p.shape != phone.shape:
        raise ValueError("shape")
    return p * np.minimum(1.0, phone / scale)


def apply(data, phones, scale):
    out = []
    for (video, t, p, valid), (phone, _box) in zip(data, phones, strict=True):
        out.append((video, t, combine(p, phone, scale), valid))
    return out


def load_phones(data, root=None):
    root = OUT if root is None else root
    folder = Path(root) / "phone-v1"
    phones = []
    for i, (video, t, _p, _valid) in enumerate(data):
        path = folder / f"{SPLIT}-{i}.npz"
        with np.load(path) as shard:
            source = shard["source"].item()
            clock = np.asarray(shard["t"])
            phone = np.asarray(shard["phone"], dtype=float)
            box = np.asarray(shard["box"], dtype=float)
        if source != video["file"]:
            raise ValueError("source")
        if clock.shape != np.asarray(t).shape or not np.array_equal(clock, t):
            raise ValueError("clock")
        if phone.shape != np.asarray(t).shape or box.shape != (len(t), 4):
            raise ValueError("shape")
        if not (np.isfinite(clock).all() and np.isfinite(phone).all() and np.isfinite(box).all()):
            raise ValueError("finite")
        phones.append((phone.copy(), box.copy()))
    return phones


def audit(data, phones):
    """Fraction of clips with any assigned tick phone>=.15, by action class."""
    clips = {}
    hits = {}
    for (video, t, _p, _valid), (phone, _box) in zip(data, phones, strict=True):
        assignment = targets(video["events"], t)
        for i, (_a, _b, label) in enumerate(video["events"]):
            clips[label] = clips.get(label, 0) + 1
            keep = assignment == i
            seen = bool(keep.any() and np.any(phone[keep] >= PHONE_CUT))
            hits[label] = hits.get(label, 0) + int(seen)
    return {
        int(label): dict(
            clips=clips[label],
            with_phone=hits[label],
            fraction=(hits[label] / clips[label]) if clips[label] else None,
        )
        for label in sorted(clips)
    }


def _row(data, high, dwell, scale):
    row = evaluate(SPLIT, data, high, dwell)
    row["scale"] = scale
    row["negative_hours"] = row["stats"]["negative_hours"]
    return row


def search(data, phones):
    rows = [_row(data, BASE_HIGH, BASE_DWELL, 0)]
    for scale in SCALES:
        gated = apply(data, phones, scale)
        for high in HIGHS:
            for dwell in DWELLS:
                rows.append(_row(gated, high, dwell, scale))
    return rows


def run(root=None):
    root = OUT if root is None else root
    data = load(SPLIT, MODEL, root)
    phones = load_phones(data, root)
    rows = search(data, phones)
    evidence = audit(data, phones)
    path = Path(root) / "phone-v1" / "comparison.json"
    path.write_text(json.dumps(rows, indent=2), encoding="utf-8")
    return dict(split=SPLIT, model=MODEL, rows=rows, audit=evidence)


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    report = run()
    print(json.dumps(report["audit"], indent=2))
    return report


if __name__ == "__main__":
    main()
