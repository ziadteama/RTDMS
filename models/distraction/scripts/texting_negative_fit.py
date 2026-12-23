"""Train-only hard-negative boost of the paired mined recipe. No val or test.

API
---
run(data) -> dict
    data: texting_mine.collect() tuple in RAM
    (images, labels, drivers, video_ids, times).
    Loads OUT/oof-v1/hard.npz and rejects drift in times, labels, video_ids,
    or driver folds. Reuses texting_mined_fit.fit with DEST=OUT/negative-v1,
    VARIANTS=(('negative', True),) and HARD_POS=-1 so only hard negatives
    get the boost. Restores those globals in finally. Writes
    OUT/negative-v1/negative/{export.json,mirror.onnx} and summary.json.
"""

import json

import numpy as np
import texting_mined_fit as mined
import texting_oof as oof
from texting_wide_data import OUT, group

VARIANT = "negative"
KEYS = ("DEST", "VARIANTS", "HARD_POS")
PAIRED_POS = 0.1


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    part.replace(path)


def aligned(data):
    images, labels, drivers, video_ids, times = oof.check(*data)
    path = OUT / "oof-v1" / "hard.npz"
    with np.load(path) as saved:
        times_ok = np.array_equal(np.asarray(saved["times"], dtype=float), times)
        labels_ok = np.array_equal(np.asarray(saved["labels"]), labels)
        videos_ok = np.array_equal(np.asarray(saved["video_ids"]), video_ids)
        folds_ok = np.array_equal(np.asarray(saved["fold"]), oof.folds(drivers))
        p = np.asarray(saved["p"], dtype=float)
    if not (times_ok and labels_ok and videos_ok and folds_ok):
        raise ValueError("drift")
    if p.shape != (len(images),) or not np.isfinite(p).all():
        raise ValueError("p")
    return images, labels, p


def counts(labels, p):
    grouped = group(np.asarray(labels, dtype=np.int64))
    p = np.asarray(p, dtype=float)
    pos = np.isin(grouped, mined.TEXTING)
    hard_neg = (~pos) & (p >= mined.HARD_NEG)
    hard_pos = pos & (p <= PAIRED_POS)
    return dict(
        frames=int(len(labels)),
        hard_negative=int(hard_neg.sum()),
        hard_positive=int(hard_pos.sum()),
        boosted=int(hard_neg.sum()),
        hard_pos=float(-1),
        threshold=float(mined.HARD_NEG),
    )


def fit_negative(images, labels, p):
    saved = {key: getattr(mined, key) for key in KEYS}
    try:
        mined.DEST = OUT / "negative-v1"
        mined.VARIANTS = (("negative", True),)
        mined.HARD_POS = -1
        return mined.fit(images, labels, p)
    finally:
        for key, value in saved.items():
            setattr(mined, key, value)


def run(data):
    """Fit the hard-negative-only variant on the in-RAM collect() tuple."""
    images, labels, p = aligned(data)
    reports = fit_negative(images, labels, p)
    summary = counts(labels, p)
    summary["export"] = reports[VARIANT]
    save_json(OUT / "negative-v1" / "summary.json", summary)
    folder = OUT / "negative-v1" / VARIANT
    if not (folder / "export.json").exists() or not (folder / "mirror.onnx").exists():
        raise ValueError("missing export")
    return summary


if __name__ == "__main__":
    from texting_mine import collect

    run(collect())
