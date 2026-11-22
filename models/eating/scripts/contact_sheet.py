"""Create one deterministic JPEG review grid per training class."""

import argparse
import sys
from math import ceil
from pathlib import Path
from random import Random

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.datasets.manifests import crop_path
from rtdms_eating.datasets.prepare_data import load_data_config, read_csv
from rtdms_eating.datasets.sources import CLASSES


def contact_sheets(root: Path, count: int, seed: int) -> list[Path]:
    by_class: dict[str, list[dict[str, str]]] = {label: [] for label in CLASSES}
    for row in read_csv(root / "frames_train.csv"):
        by_class[row["label"]].append(row)
    rng = Random(seed)
    output = root / "contact_sheets"
    output.mkdir(exist_ok=True)
    paths = []
    tile, caption = 224, 24
    for label, rows in by_class.items():
        picked = rng.sample(rows, min(count, len(rows)))
        columns = min(8, max(1, len(picked)))
        grid = np.full(
            (max(1, ceil(len(picked) / columns)) * (tile + caption), columns * tile),
            235,
            dtype=np.uint8,
        )
        for i, row in enumerate(picked):
            image = cv2.imread(str(crop_path(row, root)), cv2.IMREAD_GRAYSCALE)
            if image is None or image.shape != (tile, tile):
                raise ValueError(f"Missing or invalid crop: {row['path']}")
            y, x = (i // columns) * (tile + caption), (i % columns) * tile
            grid[y : y + tile, x : x + tile] = image
            cv2.putText(
                grid,
                row["driver"],
                (x + 5, y + tile + 17),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                20,
                1,
                cv2.LINE_AA,
            )
        if not picked:
            cv2.putText(
                grid,
                "No training crops",
                (10, 30),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.5,
                20,
                1,
                cv2.LINE_AA,
            )
        path = output / f"{label}.jpg"
        if not cv2.imwrite(str(path), grid):
            raise OSError(f"Cannot write {path}")
        paths.append(path)
    return paths


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "data.yaml")
    parser.add_argument("--count", type=int, default=48, help="Maximum crops per class")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    try:
        for path in contact_sheets(load_data_config(args.config).out_root, args.count, args.seed):
            print(path)
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
