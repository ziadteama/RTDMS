"""Validation-only sensitivity to driver selection. No re-tuning or re-inference."""

import argparse
import json
from pathlib import Path

import numpy as np


def interval(rows, seed=120):
    if len(rows) < 2:
        raise ValueError("at least two independent drivers required")
    array = np.asarray(
        [[r["hits"], r["positives"], r["false_alarms"], r["negative_hours"]] for r in rows],
        dtype=float,
    )
    ids = np.random.default_rng(seed).integers(len(rows), size=(5000, len(rows)))
    totals = array[ids].sum(axis=1)

    def ratio(a, b):
        valid = totals[:, b] > 0
        if not valid.any():
            return None
        return np.quantile(totals[valid, a] / totals[valid, b], [0.025, 0.975]).tolist()

    return dict(recall=ratio(0, 1), false_per_hour=ratio(2, 3))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("report", type=Path)
    args = p.parse_args()
    print(interval(json.loads(args.report.read_text())["by_driver"]))
