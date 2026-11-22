"""Build and validate driver-disjoint folds for frame feature extraction."""

import csv
import json
import random
from collections import defaultdict
from pathlib import Path

ACTIVITIES = ("EATING", "DRINKING")


def training_drivers(rows: list[dict[str, str]]) -> set[str]:
    if not rows or any(row.get("split") != "train" or not row.get("driver") for row in rows):
        raise ValueError("Expected a nonempty TRAIN manifest with a driver on every row")
    return {row["driver"] for row in rows}


def make_folds(manifest: Path, out: Path, k: int = 3, seed: int = 42) -> Path:
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        rows = list(csv.DictReader(stream))
    drivers = sorted(training_drivers(rows))
    if not 2 <= k <= len(drivers):
        raise ValueError("Expected between two folds and the number of training drivers")
    segments = defaultdict(set)
    for row in rows:
        if row["label"] in ACTIVITIES and row["segment_id"]:
            segments[row["driver"], row["label"]].add((row["video"], row["segment_id"]))
    counts = {
        driver: [len(segments[driver, label]) for label in ACTIVITIES] + [1] for driver in drivers
    }
    targets = [max(sum(column) / k, 1) for column in zip(*counts.values(), strict=True)]
    rng = random.Random(seed)
    rng.shuffle(drivers)
    drivers.sort(
        key=lambda driver: (
            -sum(
                (count / target) ** 2 for count, target in zip(counts[driver], targets, strict=True)
            )
        )
    )
    folds: list[list[str]] = [[] for _ in range(k)]
    totals = [[0] * len(targets) for _ in folds]

    def cost(fold: int, driver: str) -> float:
        # Increase in squared normalized load, including driver count for sparse classes.
        return sum(
            (2 * load + count) * count / target**2
            for load, count, target in zip(totals[fold], counts[driver], targets, strict=True)
        )

    for i, driver in enumerate(drivers):
        fold = i if i < k else min(range(k), key=lambda fold: cost(fold, driver))
        folds[fold].append(driver)
        totals[fold] = [a + b for a, b in zip(totals[fold], counts[driver], strict=True)]

    paths = [out / f"fold_{fold}.txt" for fold in range(k)]
    if set(out.glob("fold_*.txt")) - set(paths):
        raise ValueError(f"{out}: choose a new directory when changing the number of folds")
    out.mkdir(parents=True, exist_ok=True)
    summary = {}
    for fold, path in enumerate(paths):
        held_out = sorted(folds[fold])
        path.write_text("\n".join(held_out) + "\n", encoding="utf-8")
        summary[fold] = {
            "drivers": held_out,
            "segments": dict(zip(ACTIVITIES, totals[fold][:-1], strict=True)),
        }
    (out / "folds.json").write_text(
        json.dumps({"manifest": str(manifest), "k": k, "seed": seed, "folds": summary}, indent=2)
        + "\n",
        encoding="utf-8",
    )
    return out


def load_folds(directory: Path, drivers: set[str]) -> dict[int, list[str]]:
    folds = {}
    seen: set[str] = set()
    for path in sorted(directory.glob("fold_*.txt")):
        fold = int(path.stem.removeprefix("fold_"))
        held_out = [
            line.strip()
            for line in path.read_text(encoding="utf-8-sig").splitlines()
            if line.strip()
        ]
        if not held_out or fold in folds:
            raise ValueError(f"{path}: empty or duplicate fold")
        for driver in held_out:
            if driver in seen:
                raise ValueError(f"Training driver {driver!r} is covered more than once")
            seen.add(driver)
        folds[fold] = held_out
    if drivers - seen:
        raise ValueError(f"Uncovered training drivers: {sorted(drivers - seen)}")
    if seen - drivers:
        raise ValueError(f"Unknown training drivers in folds: {sorted(seen - drivers)}")
    if len(folds) < 2:
        raise ValueError("Expected at least two folds")
    return folds
