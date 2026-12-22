"""Train the shipped model on all development drivers and write the files the Pi loads.

    python final.py --threshold 0.456       # writes models/eating_v1/

Uses the settings chosen by cross-validation; nothing here looks at the sealed drivers.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import numpy as np
import torch

from episodes import ROOT
from train import fit as fit_motion
from train import load
from video import fit as fit_video
from video import predict
from x3d import Flat

from rtdms_distraction.eating_model import Judge, clip_input, motion_scores

DEST = Path(__file__).resolve().parents[2] / "models/eating_v1"
COPIES, WEIGHT = 5, 0.5


def example(net, nets):
    """A made-up input (no person in it), pushed until the picture network is undecided: there a
    faulty engine shows at once."""
    rng = np.random.default_rng(0)
    small = torch.from_numpy(rng.random((20, 1, 8, 8)).astype(np.float32)).requires_grad_()
    opt = torch.optim.Adam([small], 0.03)
    for _ in range(300):
        pics = torch.nn.functional.interpolate(small.clamp(0, 1), size=(128, 128), mode="bilinear")
        v = net(pics[-16:, :, 8:120, 8:120])[0, 1]
        if abs(float(v.detach()) - 0.5) < 0.05:
            break
        opt.zero_grad()
        ((v - 0.5) ** 2).backward()
        opt.step()
    pics = (pics[:, 0].detach().numpy() * 255).astype(np.uint8)
    x = rng.normal(0, 0.7, (20, 18)).astype(np.float32)
    with torch.no_grad():
        v = float(net(torch.from_numpy(clip_input(list(pics))))[0, 1])
    return x, pics, v, WEIGHT * float(motion_scores(x, nets)[1]) + (1 - WEIGHT) * v


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--threshold", type=float, required=True)
    args = ap.parse_args()
    out = ROOT / "runs/final"
    out.mkdir(parents=True, exist_ok=True)
    DEST.mkdir(parents=True, exist_ok=True)
    vids, x, t, vid, y = load()
    domain = np.array([v["name"][0] for v in vids])[vid]
    every = np.ones(len(y), bool)

    nets = [{k: v.cpu().numpy() for k, v in
             fit_motion("motion", x, None, y, every, 15, s, domain).state_dict().items()
             if k != "steps"} for s in range(COPIES)]
    np.savez(DEST / "bite_motion.npz", **{f"{s}/{k}": v for s, n in enumerate(nets)
                                          for k, v in n.items()})
    crops = np.load(ROOT / "feat/crops_windows.npy")
    if (out / "x3d.pt").exists():
        from video import build
        net = build("x3d").eval()
        net.load_state_dict(torch.load(out / "x3d.pt", weights_only=True))
    else:
        soft = np.load(ROOT / "runs/video/soft.npy").mean(0)
        net = fit_video(crops, y, every, domain, 10, 0, "x3d", soft, 4800)
        torch.save(net.state_dict(), out / "x3d.pt")
    some = np.arange(0, len(y), 45)
    want = WEIGHT * np.array([motion_scores(x[i], nets)[1] for i in some])
    want += (1 - WEIGHT) * predict(net, crops, some)[:, 1]

    flat = Flat(net.cpu()).eval()
    torch.onnx.export(flat, torch.zeros(16, 1, 112, 112), DEST / "bite_video.onnx",
                      opset_version=13, dynamo=False, input_names=["x"], output_names=["p"])
    cx, pics, v, p = example(flat, nets)
    np.savez_compressed(DEST / "check.npz", x=cx, pictures=pics, p=p)
    (DEST / "eating_params.json").write_text(json.dumps(
        {"threshold": args.threshold, "motion_weight": WEIGHT, "motion": "bite_motion.npz",
         "motion_copies": COPIES, "video": "bite_video.onnx", "check": "check.npz"},
        indent=2) + "\n")
    judge = Judge(DEST)
    got = np.array([judge(x[i], [c if c.any() else None for c in crops[i]]) for i in some])
    print(f"check example: picture network {v:.3f}, together {p:.3f}")
    print(f"runtime against training code on {len(some)} windows: largest difference "
          f"{np.abs(got - want).max():.4f}")
