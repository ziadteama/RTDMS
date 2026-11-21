"""Review sampled SynDD detections and the effective v2 crops in one JPEG."""

import argparse
import json
import sys
from dataclasses import replace
from pathlib import Path
from random import Random

import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.datasets.face_roi import open_face_detector, sample_video
from rtdms_eating.datasets.prepare_data import DataConfig, load_data_config, read_csv
from rtdms_eating.datasets.preprocessing import compute_roi, crop_and_resize


def roi_sheet(cfg: DataConfig, count: int, seed: int) -> Path:
    params = cfg.face_roi
    if params is None:
        raise ValueError("ROI review requires a face_calibrated config")
    rows = list(read_csv(cfg.out_root / "roi_calibration.csv"))
    if not rows:
        raise ValueError("ROI review requires at least one calibrated recording")
    picked = Random(seed).sample(rows, min(count, len(rows)))
    panels = []
    with open_face_detector(params) as detect:
        for row in picked:
            fallback = row["fallback_used"] == "True"
            roi = cfg.syndd_roi
            if not fallback:
                roi = replace(roi, box=tuple(json.loads(row["box"])), margin=0, square=True)
            path = Path(row["video"])
            tiles = []
            for gray in sample_video(path, 3):
                crop_box = compute_roi(gray.shape, roi)
                crop = crop_and_resize(gray, crop_box)
                scene = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
                for x, y, w, h in detect(gray):
                    cv2.rectangle(scene, (x, y), (x + w - 1, y + h - 1), (0, 225, 255), 3)
                x0, y0, x1, y1 = crop_box
                cv2.rectangle(scene, (x0, y0), (x1 - 1, y1 - 1), (80, 230, 80), 3)
                scale = min(360 / gray.shape[1], 224 / gray.shape[0])
                scene = cv2.resize(scene, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
                tile = np.zeros((224, 584, 3), dtype=np.uint8)
                tile[: scene.shape[0], : scene.shape[1]] = scene
                tile[:, 360:] = cv2.cvtColor(crop, cv2.COLOR_GRAY2BGR)
                tiles.append(tile)

            board = np.zeros((252, 584 * 3, 3), dtype=np.uint8)
            for index, tile in enumerate(tiles):
                board[28:, index * 584 : (index + 1) * 584] = tile
            label = (
                f"{row['driver']} / {path.name}  |  {row['reason']}  |  "
                f"{row['n_detections']} detections  |  {row['crop_side_px']} px"
            )
            cv2.putText(board, label, (8, 19), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
            panels.append(board)
    output = cfg.out_root / "roi_sheet.jpg"
    if not cv2.imwrite(str(output), np.vstack(panels)):
        raise OSError(f"Cannot write {output}")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "data_v2.yaml")
    parser.add_argument("--count", type=int, default=12, help="Maximum number of videos")
    parser.add_argument("--seed", type=int, default=42)
    args = parser.parse_args()
    if args.count < 1:
        parser.error("--count must be positive")
    try:
        print(roi_sheet(load_data_config(args.config), args.count, args.seed))
    except (OSError, ValueError, cv2.error) as exc:
        parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
