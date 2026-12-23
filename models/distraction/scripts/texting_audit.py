"""Verify fresh SynDD shards and report coverage without displaying images."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
from texting_raw import FILTER, targets


def audit(root, split):
    data = json.loads((root / "manifest.json").read_text())
    if split not in {"train", "val"} or data["filter"] != FILTER:
        raise ValueError("split or filter mismatch")
    groups = {}
    counts = dict(
        videos=0,
        ticks=0,
        conflicts=0,
        events=0,
        empty=0,
        positive=0,
        no_positive_samples=0,
        training_ticks=0,
        training_positive=0,
        flat=0,
    )
    for name, v in data["videos"].items():
        if v["split"] == "quarantine":
            continue
        if groups.setdefault(v["driver"], v["split"]) != v["split"]:
            raise ValueError("subject leak")
        if v["split"] != split:
            continue
        expected = hashlib.sha256(json.dumps([v, FILTER], sort_keys=True).encode()).hexdigest()
        with np.load(root / split / (name + ".npz")) as z:
            times = (np.arange(int(z["decoded"])) + 0.5) / 2
            event = targets(v["events"], times)
            keep = event >= 0
            pixels = z["gray"]
            if (
                not np.array_equal(z["event"], event[keep])
                or not np.array_equal(z["t"], times[keep])
                or pixels.shape != (keep.sum(), 72, 256)
                or pixels.dtype != np.uint8
                or expected != z["fingerprint"].item()
            ):
                raise ValueError("shard mismatch")
            counts["videos"] += 1
            counts["ticks"] += len(pixels)
            counts["conflicts"] += int((event == -2).sum())
            counts["flat"] += int((np.ptp(pixels, axis=(1, 2)) < 8).sum())
            for i, (a, b, c) in enumerate(v["events"]):
                usable = int(((event == i) & (times >= a + 0.5) & (times < b - 0.5)).sum())
                counts["events"] += 1
                counts["empty"] += int(not usable)
                counts["training_ticks"] += usable
                if c in (5, 6):
                    counts["positive"] += 1
                    counts["training_positive"] += usable
                    counts["no_positive_samples"] += int(not usable)
    return counts


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("split", choices=["train", "val"])
    args = p.parse_args()
    stats = audit(args.root, args.split)
    print(stats)
    (args.root / f"audit-{args.split}.json").write_text(json.dumps(stats, indent=2))
