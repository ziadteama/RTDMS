"""Bite classifier: is this hand-at-mouth moment a bite? Cross-validated by driver.

    python train.py --use motion|image|both [--folds 0,1,2,3,4] [--tag name]

Writes out-of-fold probabilities to runs/<tag>/oof.npz; report.py turns them into events.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
from torchvision.models import mobilenet_v3_small

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT, SPLITS  # noqa: E402

from rtdms_distraction.eating import FEATURES, FRAMES, frame_steps  # noqa: E402

IMAGENET = Path.home() / ".cache/torch/hub/checkpoints/mobilenet_v3_small-047dcff4.pth"
CLASSES = ("other", "bite", "drink", "call", "yawn", "hand")
GROUP = {"drinking": 2, "call_right": 3, "call_left": 3, "talking_on_phone": 3, "yawning": 4,
         "hand_on_head": 5, "singing": 0}


def load(stem: str = "windows"):
    data = np.load(ROOT / "feat" / f"{stem}.npz")
    vids = json.loads(str(data["videos"]))
    x, t, vid, y = [], [], [], []
    for i, v in enumerate(vids):
        for tt, xx in zip(data[f"t_{i}"], data[f"x_{i}"]):
            lab = v["labels"]
            if any(a <= tt <= b for a, b in lab["ignore"]):
                c = -1
            elif any(a <= tt <= b + 1 for a, b in lab["eat"]):
                c = 1
            elif any(a - 2 <= tt <= b + 4 for a, b in lab["eat"]):
                c = -1  # label edges are rough: neither a bite nor a safe negative
            else:
                c = next((GROUP.get(n, 0) for a, b, n in lab["other"] if a <= tt <= b + 1), 0)
            x.append(xx)
            t.append(tt)
            vid.append(i)
            y.append(c)
    x, y, vid = np.array(x, np.float32), np.array(y), np.array(vid)
    # Drive&Act also calls unwrapping food in the lap "eating": not a bite, not a safe negative.
    ok, d = FEATURES.index("near_ok"), FEATURES.index("near_d")
    closest = np.where(x[:, :, ok] > 0, x[:, :, d], 9).min(1)
    dna = np.array([v["name"].startswith("dna") for v in vids])[vid]
    y[(y == 1) & dna & (closest > 0.8)] = -1
    return vids, x, np.array(t), vid, y


def pictures(stem: str) -> torch.Tensor:
    """The student's pictures of every window on the GPU (about 1.2 GB)."""
    every = np.load(ROOT / "feat" / f"crops_{stem}.npy", mmap_mode="r")
    return torch.from_numpy(np.ascontiguousarray(every[:, frame_steps()])).cuda()


class BiteNet(nn.Module):
    """Per-picture CNN features and motion rows, joined over time by a small GRU."""

    def __init__(self, use: str, hidden: int = 64):
        super().__init__()
        self.use = use
        width = 0
        if use != "motion":
            net = mobilenet_v3_small()
            net.load_state_dict(torch.load(IMAGENET, weights_only=True))
            self.cnn, self.shrink = net.features, nn.Linear(576, 48)
            width += 48
        if use != "image":
            self.motion = nn.Sequential(nn.Conv1d(len(FEATURES), 48, 3, padding=1), nn.ReLU(),
                                        nn.Conv1d(48, 48, 3, padding=1), nn.ReLU())
            width += 48
        self.drop = nn.Dropout(0.4)
        self.gru = nn.GRU(width, hidden, batch_first=True, bidirectional=True)
        self.head = nn.Linear(4 * hidden, len(CLASSES))
        self.register_buffer("steps", torch.as_tensor(frame_steps().copy()))

    def forward(self, x: torch.Tensor, img: torch.Tensor | None) -> torch.Tensor:
        parts = []
        if self.use != "motion":
            b, n, h, w = img.shape
            z = (img.reshape(b * n, 1, h, w) - 0.45) / 0.226
            z = self.cnn(z.expand(-1, 3, -1, -1)).mean((2, 3))
            parts.append(F.relu(self.shrink(z)).reshape(b, n, -1))
        if self.use != "image":
            parts.append(self.motion(x.transpose(1, 2)).transpose(1, 2)[:, self.steps])
        h, _ = self.gru(self.drop(torch.cat(parts, -1)))
        return self.head(self.drop(torch.cat([h.mean(1), h.amax(1)], -1)))


def augment(x, img, rng):
    """Mirror, exposure, small zoom and shift, a grey patch, dropped motion rows."""
    b = len(x)
    if img is not None:
        flip = torch.rand(b, device=img.device) < 0.5
        img = torch.where(flip[:, None, None, None], img.flip(-1), img)
        s = 1 + 0.3 * (torch.rand(b, device=img.device) - 0.5)
        rot = 0.35 * (torch.rand(b, device=img.device) - 0.5)
        theta = torch.zeros(b, 2, 3, device=img.device)
        theta[:, 0, 0] = s * torch.cos(rot)
        theta[:, 0, 1] = -s * torch.sin(rot)
        theta[:, 1, 0] = s * torch.sin(rot)
        theta[:, 1, 1] = s * torch.cos(rot)
        theta[:, :, 2] = 0.2 * (torch.rand(b, 2, device=img.device) - 0.5)
        img = F.grid_sample(img, F.affine_grid(theta, img.shape, align_corners=False),
                            padding_mode="border", align_corners=False)
        gamma = torch.exp(0.8 * (torch.rand(b, 1, 1, 1, device=img.device) - 0.5))
        gain = 0.7 + 0.6 * torch.rand(b, 1, 1, 1, device=img.device)
        img = (img.clamp(0, 1) ** gamma * gain + 0.03 * torch.randn_like(img)).clamp(0, 1)
        if rng.random() < 0.5:
            hy, hx = rng.integers(0, 84, 2)
            img[:, :, hy:hy + 28, hx:hx + 28] = float(rng.random())
    keep = (torch.rand(b, x.shape[1], 1, device=x.device) > 0.1).float()
    x = x * (1 + 0.1 * (torch.rand(b, 1, x.shape[2], device=x.device) - 0.5)) * keep
    return x + 0.03 * torch.randn_like(x), img


def fit(use, x, img, y, train, epochs, seed, domain=None, dev="cuda"):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = BiteNet(use).to(dev)
    new = [p for n, p in net.named_parameters() if not n.startswith("cnn")]
    groups = [{"params": new, "lr": 1e-3}]
    if use != "motion":
        groups.append({"params": net.cnn.parameters(), "lr": 2e-4})
    opt = torch.optim.AdamW(groups, weight_decay=0.05)
    idx = np.flatnonzero(train & (y >= 0))
    count = np.bincount(y[idx], minlength=len(CLASSES)).clip(1)
    weight = np.sqrt(count.max() / count)[y[idx]]
    weight[y[idx] == 1] *= 1.5
    if domain is not None:  # equal say for both cabins, or the cabin itself predicts "bite"
        for c in np.unique(y[idx]):
            for m in np.unique(domain):
                part = (y[idx] == c) & (domain[idx] == m)
                weight[part] *= np.sqrt((y[idx] == c).sum() / max(1, part.sum()) / 2)
    batch, per = 48, max(1, len(idx) // 48)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, [g["lr"] for g in groups],
                                                total_steps=epochs * per)
    for _ in range(epochs):
        net.train()
        order = rng.choice(idx, per * batch, p=weight / weight.sum())
        for k in range(per):
            i = np.sort(order[k * batch:(k + 1) * batch])
            xb = torch.from_numpy(x[i]).to(dev)
            ib = None if use == "motion" else img[torch.from_numpy(i).to(dev)].float() / 255
            xb, ib = augment(xb, ib, rng)
            with torch.autocast(dev, torch.bfloat16):
                loss = F.cross_entropy(net(xb, ib).float(), torch.from_numpy(y[i]).to(dev),
                                       label_smoothing=0.05)
            opt.zero_grad(set_to_none=True)
            loss.backward()
            nn.utils.clip_grad_norm_(net.parameters(), 5)
            opt.step()
            sched.step()
    return net.eval()


@torch.no_grad()
def predict(net, x, img, idx, dev="cuda"):
    out = []
    for k in range(0, len(idx), 128):
        i = idx[k:k + 128]
        ib = None if net.use == "motion" else img[torch.from_numpy(i).to(dev)].float() / 255
        out.append(net(torch.from_numpy(x[i]).to(dev), ib).float().softmax(-1).cpu().numpy())
    return np.concatenate(out) if out else np.zeros((0, len(CLASSES)))


def fold_of(vids):
    folds = {f"syndd_{u}": k for u, k in SPLITS["syndd_dev"].items()}
    folds |= {f"dna_{u}": k for u, k in SPLITS["dna_dev"].items()}
    return np.array([folds[v["name"].rsplit("_", 1)[0]] for v in vids])


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--use", choices=("motion", "image", "both"), default="both")
    ap.add_argument("--folds", default="0,1,2,3,4")
    ap.add_argument("--epochs", type=int, default=20)
    ap.add_argument("--seeds", type=int, default=1)
    ap.add_argument("--tag")
    args = ap.parse_args()
    vids, x, t, vid, y = load()
    img = None if args.use == "motion" else pictures("windows")
    fold = fold_of(vids)[vid]
    domain = np.array([v["name"][0] for v in vids])[vid]
    out = ROOT / "runs" / (args.tag or args.use)
    out.mkdir(parents=True, exist_ok=True)
    prob = np.full((len(y), len(CLASSES)), np.nan, np.float32)
    for k in map(int, args.folds.split(",")):
        test = np.flatnonzero(fold == k)
        ps = [predict(fit(args.use, x, img, y, fold != k, args.epochs, s, domain),
                      x, img, test)
              for s in range(args.seeds)]
        prob[test] = np.mean(ps, 0)
        print("fold", k, "windows", len(test), "bites", int((y[test] == 1).sum()), flush=True)
    np.savez(out / "oof.npz", prob=prob, y=y, t=t, vid=vid)
