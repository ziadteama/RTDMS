"""Large video network on the same windows: how far can pictures go? Also the student's teacher.

    python video.py [--folds 0,1,2,3,4] [--epochs 5] [--tag video]
    python soft.py
    python video.py --net x3d --soft --epochs 12 --tag x3d     # the student, for the Pi

Teacher: R(2+1)D-18 pretrained on Kinetics-400 (torchvision), laptop only.
Student: X3D-S (x3d.py), learning from the labels and from the teacher's scores.
"""

from __future__ import annotations

import argparse
import sys
import time
from pathlib import Path

import numpy as np
import torch
import torch.nn.functional as F
from torch import nn
from torchvision.models.video import r2plus1d_18

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402
from train import CLASSES, augment, fold_of, load  # noqa: E402
from x3d import X3D  # noqa: E402

CLIP, PX = 16, 112


def build(name: str = "r2plus1d") -> nn.Module:
    if name == "x3d":
        return X3D(len(CLASSES)).cuda()
    net = r2plus1d_18()
    net.load_state_dict(torch.load(ROOT / "weights/r2plus1d_18.pth", weights_only=True))
    net.fc = nn.Sequential(nn.Dropout(0.5), nn.Linear(512, len(CLASSES)))
    return net.cuda()


def clip(net: nn.Module, img: torch.Tensor) -> torch.Tensor:
    """(batch, time, H, W) in 0..1 -> the network's own input layout."""
    if isinstance(net, X3D):
        return img.unsqueeze(1)
    return ((img - 0.4) / 0.22).unsqueeze(1).expand(-1, 3, -1, -1, -1)


def batch(crops, i, rng=None):
    """Pictures of windows i in 0..1. Steady clips hold 10 per second and the network takes every
    second one; with rng the end moves by up to 0.3 s and the speed by up to a quarter."""
    if crops.shape[1] == 20:  # first version: 5 per second, cut one by one
        return torch.from_numpy(np.ascontiguousarray(crops[i][:, -CLIP:])).cuda().float() / 255
    last, back = crops.shape[1] - 1, 2 * np.arange(CLIP - 1, -1, -1)
    step = np.tile(last - back, (len(i), 1))
    if rng is not None:
        speed = np.exp(rng.uniform(np.log(0.8), np.log(1.25), (len(i), 1)))
        step = np.clip(last - rng.integers(0, 4, (len(i), 1)) - np.round(back * speed), 0, last)
    img = np.stack([crops[a][s.astype(int)] for a, s in zip(i, step, strict=True)])
    return torch.from_numpy(img).cuda().float() / 255


def fit(crops, y, train, domain, epochs, seed, name="r2plus1d", soft=None, samples=3200, size=16):
    torch.manual_seed(seed)
    rng = np.random.default_rng(seed)
    net = build(name)
    lr = 3e-4 if name == "x3d" else 1e-4
    head = list(net.fc.parameters())
    body = [p for n, p in net.named_parameters() if not n.startswith("fc")]
    opt = torch.optim.AdamW([{"params": body, "lr": lr}, {"params": head, "lr": 1e-3}],
                            weight_decay=0.05)
    steps = samples // size
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, [lr, 1e-3], total_steps=epochs * steps)
    target = np.eye(len(CLASSES), dtype=np.float32)[y] * 0.9 + 0.1 / len(CLASSES)
    use = y >= 0
    if soft is not None:  # half label, half teacher; the teacher alone where the label is unsure
        target = np.where(use[:, None], (target + soft) / 2, soft)
        use = use | True
    idx = np.flatnonzero(train & use)
    group = np.array([f"{a}{b}" for a, b in zip(y[idx], domain[idx])])
    names, inv, count = np.unique(group, return_inverse=True, return_counts=True)
    w = (1 / np.sqrt(count))[inv]
    w[y[idx] == 1] *= 1.5
    scaler = torch.amp.GradScaler()
    dummy = torch.zeros(size, 1, 1, device="cuda")
    for _ in range(epochs):
        net.train()
        for m in net.modules():  # tiny batches: keep the pretrained normalisation
            if isinstance(m, nn.BatchNorm3d):
                m.eval()
        order = rng.choice(idx, samples, p=w / w.sum())
        for k in range(steps):
            i = order[k * size:(k + 1) * size]
            img = augment(dummy, batch(crops, i, rng), rng)[1]
            a, b = rng.integers(0, 17, 2)
            with torch.autocast("cuda"):
                loss = F.cross_entropy(net(clip(net, img[:, :, a:a + PX, b:b + PX])),
                                       torch.from_numpy(target[i]).cuda())
            opt.zero_grad(set_to_none=True)
            scaler.scale(loss).backward()
            scaler.unscale_(opt)
            nn.utils.clip_grad_norm_(net.parameters(), 5)
            scaler.step(opt)
            scaler.update()
            sched.step()
    return net.eval()


@torch.no_grad()
def predict(net, crops, idx):
    out = []
    for k in range(0, len(idx), 32):
        img = batch(crops, idx[k:k + 32])[:, :, 8:120, 8:120]
        with torch.autocast("cuda"):
            p = net(clip(net, img)).float().softmax(-1)
            if not isinstance(net, X3D):  # the Pi gets one pass, so the student is scored on one
                p = (p + net(clip(net, img.flip(-1))).float().softmax(-1)) / 2
        out.append(p.cpu().numpy())
    return np.concatenate(out)


def auc(s, pos):
    r = np.argsort(np.argsort(s)) + 1
    n, m = pos.sum(), (~pos).sum()
    return (r[pos].sum() - n * (n + 1) / 2) / max(1, n * m)


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--folds", default="0,1,2,3,4")
    ap.add_argument("--epochs", type=int, default=5)
    ap.add_argument("--tag", default="video")
    ap.add_argument("--net", choices=("r2plus1d", "x3d"), default="r2plus1d")
    ap.add_argument("--soft", action="store_true")
    ap.add_argument("--steady", action="store_true", help="clips from steady.py")
    ap.add_argument("--samples", type=int, default=3200)
    ap.add_argument("--seed", type=int, default=0)
    args = ap.parse_args()
    vids, x, t, vid, y = load()
    crops = np.load(ROOT / "feat" / f"{'steady' if args.steady else 'crops'}_windows.npy")
    soft = np.load(ROOT / "runs/video/soft.npy") if args.soft else None
    fold = fold_of(vids)[vid]
    domain = np.array([v["name"][0] for v in vids])[vid]
    out = ROOT / "runs" / args.tag
    out.mkdir(parents=True, exist_ok=True)
    prob = np.full((len(y), len(CLASSES)), np.nan, np.float32)
    for k in map(int, args.folds.split(",")):
        start = time.time()
        net = fit(crops, y, fold != k, domain, args.epochs, args.seed, args.net,
                  soft[k] if args.soft else None, args.samples)
        test = np.flatnonzero(fold == k)
        prob[test] = predict(net, crops, test)
        torch.save(net.state_dict(), out / f"fold{k}.pt")
        note = [f"{d} {auc(prob[s, 1], y[s] == 1):.3f}" for d in "sd"
                for s in [test[(domain[test] == d) & (y[test] >= 0)]]]
        print("fold", k, *note, f"{time.time() - start:.0f}s", flush=True)
        np.savez(out / "oof.npz", prob=prob, y=y, t=t, vid=vid)
