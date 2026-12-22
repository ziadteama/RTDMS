#!/usr/bin/env python3
"""Shipped square YOLO26n NCNN export -> the same weights with a 4:3 input, in <model>/wide/.

    python scripts/ncnn_wide.py models/det_v2d_ir_512_ncnn_model      # 512x512 -> 512x384
    python scripts/ncnn_wide.py models/det_v2d_ir_512_det_aciq_mixed_ncnn_model   # INT8, the same
    python scripts/ncnn_wide.py models/yolo26n_pose_320_ncnn_model    # 320x320 -> 320x256

The driver view is 640x480, so a quarter of a square input is grey padding. The convolutions take
any size; only the grid sizes (Reshape) and the anchor tables (MemoryData) are fixed in the export,
and those are rewritten here. No retraining and no exporter: needs numpy only. Heights are multiples
of 32 that keep the picture on the same stride grid as the square letterbox does.
"""

from __future__ import annotations

import re
import sys
from pathlib import Path

import numpy as np
import yaml

STRIDES = (8, 16, 32)


def anchors(w: int, h: int) -> tuple[bytes, bytes]:
    """(x row + y row, strides) of every anchor, as the export stores them (float32)."""
    xy, st = [], []
    for s in STRIDES:
        x, y = np.meshgrid(np.arange(w // s) + 0.5, np.arange(h // s) + 0.5)
        xy.append(np.stack([x.ravel(), y.ravel()]))
        st.append(np.full(x.size, s))
    return (np.concatenate(xy, 1).astype("<f4").tobytes(),
            np.concatenate(st).astype("<f4").tobytes())


def convert(src: Path) -> Path:
    meta = yaml.safe_load((src / "metadata.yaml").read_text(encoding="utf8"))
    size = meta["imgsz"][0]
    h = -(-size * 3 // 4 // 32) * 32  # 3/4 of the width, rounded up to the stride
    count = {(size // s) ** 2: (size // s) * (h // s) for s in STRIDES}
    count[sum(count)] = sum(count.values())
    k, lines = size // 32, []
    for line in (src / "model.ncnn.param").read_text().splitlines():
        if line.startswith(("Reshape", "MemoryData")):
            if f" 0={k} 1={k} " in line:
                line = line.replace(f" 1={k} ", f" 1={h // 32} ")
            else:
                line = re.sub(r"\b0=(\d+)", lambda m: f"0={count[int(m[1])]}", line, count=1)
        lines.append(line)
    weights = (src / "model.ncnn.bin").read_bytes()
    for old, new in zip(anchors(size, size), anchors(size, h), strict=True):
        if old not in weights:
            raise SystemExit(f"{src}: anchor table not found, not a YOLO26 export?")
        weights = weights.replace(old, new)
    out = src / "wide"
    out.mkdir(exist_ok=True)
    (out / "model.ncnn.param").write_text("\n".join(lines) + "\n", newline="\n")
    (out / "model.ncnn.bin").write_bytes(weights)
    meta["imgsz"] = [h, size]
    (out / "metadata.yaml").write_text(yaml.safe_dump(meta, sort_keys=False), encoding="utf8")
    return out


if __name__ == "__main__":
    for arg in sys.argv[1:]:
        print(convert(Path(arg)))
