"""Contact sheets for reviewing label proposals: 3x4 tiles with big ids, grouped by label.

  python scripts/texting_label_sheets.py [--out D:/rtdms-data/texting-ir-clean/labels-v1]
"""

import argparse
import csv
from pathlib import Path

import cv2
import numpy as np

OUT = Path("D:/rtdms-data/texting-ir-clean/labels-v1")
COLS, ROWS, TILE_W, TILE_H, PAD = 3, 4, 300, 220, 4


def paste_id(tile, label):
    cv2.rectangle(tile, (0, 0), (92, 40), (0, 0, 0), -1)
    cv2.putText(tile, label, (4, 32), cv2.FONT_HERSHEY_SIMPLEX, 1.1, (0, 255, 255), 3)
    return tile


def make_sheet(tiles):
    """tiles: [(id, BGR image <= 300x220)] (<= 12) -> one BGR sheet (<= 912 x 896)."""
    sheet = np.zeros((ROWS * (TILE_H + PAD), COLS * (TILE_W + PAD), 3), np.uint8)
    for i, (tid, img) in enumerate(tiles[: COLS * ROWS]):
        y, x = divmod(i, COLS)
        h, w = img.shape[:2]
        sheet[y * (TILE_H + PAD): y * (TILE_H + PAD) + h,
              x * (TILE_W + PAD): x * (TILE_W + PAD) + w] = paste_id(img.copy(), tid)
    return sheet


def chunks(ids, n=COLS * ROWS):
    return [ids[i: i + n] for i in range(0, len(ids), n)]


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    out = ap.parse_args().out
    rows = list(csv.DictReader((out / "manifest.csv").open()))
    (out / "sheets").mkdir(exist_ok=True)
    index = []
    for label in sorted({r["proposed_label"] for r in rows}):
        ids = [r for r in rows if r["proposed_label"] == label]
        for n, group in enumerate(chunks(ids), 1):
            name = f"sheets/{label}-{n:02d}.png"
            tiles = [(r["id"], cv2.imread(str(out / r["tile_path"]))) for r in group]
            cv2.imwrite(str(out / name), make_sheet(tiles))
            index.append({"sheet": name, "proposed_label": label,
                          "ids": " ".join(r["id"] for r in group)})
    with (out / "sheets" / "index.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, ["sheet", "proposed_label", "ids"])
        wr.writeheader()
        wr.writerows(index)
    print(len(index), "sheets")


if __name__ == "__main__":
    main()
