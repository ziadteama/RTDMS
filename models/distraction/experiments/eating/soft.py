"""Teacher scores for the student: fold k's targets come from the teacher that never saw fold k.

    python soft.py        # writes runs/video/soft.npy (fold, window, class)
"""

import sys
from pathlib import Path

import numpy as np
import torch

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402
from video import build, predict  # noqa: E402

crops = np.load(ROOT / "feat/crops_windows.npy", mmap_mode="r")
out = np.zeros((5, len(crops), 6), np.float32)
for k in range(5):
    net = build()
    net.load_state_dict(torch.load(ROOT / f"runs/video/fold{k}.pt", weights_only=True))
    out[k] = predict(net.eval(), crops, np.arange(len(crops)))
    np.save(ROOT / "runs/video/soft.npy", out)
    print("fold", k, flush=True)
