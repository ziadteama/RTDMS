"""Drive&Act only. Fit a phone and contact localization pilot from provisional ROI marks."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from texting_spatial import Spatial
from torch import nn
from torch.nn import functional as F


class Locator(Spatial):
    def __init__(self):
        super().__init__()
        self.head[-1] = nn.Conv2d(32, 2, 1)
        nn.init.constant_(self.head[-1].bias, -3.0)
        self.quality = nn.Identity()

    def forward(self, x):
        return super().forward(x)[0]


def preprocess(gray):
    if gray.shape != (1024, 1280) or gray.dtype != np.uint8:
        raise ValueError("expected original mirror geometry")
    view = cv2.resize(gray[480:, 400:1200], (256, 174), interpolation=cv2.INTER_AREA)
    return cv2.createCLAHE(clipLimit=2, tileGridSize=(4, 4)).apply(view)


def targets(mark):
    if mark == []:
        return np.zeros((2, 44, 64), np.float32)
    a, b, c, d, x, y = mark
    if not (0 <= a < c <= 256 and 0 <= b < d <= 174 and a <= x <= c and b <= y <= d):
        raise ValueError("invalid mark")
    yy, xx = np.mgrid[:44, :64]
    return np.array(
        [
            np.exp(-((xx * 4 + 2 - u) ** 2 + (yy * 4 + 2 - v) ** 2) / 98)
            for u, v in [((a + c) / 2, (b + d) / 2), (x, y)]
        ],
        dtype=np.float32,
    )


def checked(root):
    index = json.loads((root / "index.json").read_text())
    records = json.loads((root / "pilot-roi/draft.json").read_text())["rows"]
    seen = set()
    drivers = {}
    for r in records:
        v = index[r["file"]]
        e = v["events"][r["event"]]
        key = (r["file"], r["frame"])
        if key in seen or not any(a <= r["frame"] < b for a, b in e["spans"]):
            raise ValueError("duplicate frame or label drift")
        seen.add(key)
        if (
            r["split"] not in ("train", "val")
            or v["split"] != r["split"]
            or e["activity"] != r["activity"]
            or drivers.setdefault(v["driver"], v["split"]) != v["split"]
        ):
            raise ValueError("split or activity mismatch")
    return records


def load(root, rows, split):
    images, labels, marks = [], [], []
    selected = [r for r in rows if r["split"] == split and r["mark"] is not None]
    for name in sorted({r["file"] for r in selected}):
        cap = cv2.VideoCapture(str(root / name))
        try:
            for r in sorted((r for r in selected if r["file"] == name), key=lambda r: r["frame"]):
                cap.set(cv2.CAP_PROP_POS_FRAMES, r["frame"])
                ok, img = cap.read()
                if not ok:
                    raise ValueError("decode failed")
                images.append(preprocess(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)))
                labels.append(targets(r["mark"]))
                marks.append(r["mark"])
        finally:
            cap.release()
    x = torch.from_numpy(np.stack(images)).cuda().float()[:, None] / 127.5 - 1
    return F.pad(x, (0, 0, 0, 2), value=-1), torch.from_numpy(np.stack(labels)).cuda(), marks


def measure(pred, marks):
    centers = contacts = joint = positive = 0
    evidence = []
    for pair, mark in zip(pred, marks, strict=True):
        y, x = np.unravel_index(np.argmax(pair[0]), pair[0].shape)
        local = pair[1, max(y - 5, 0) : y + 6, max(x - 5, 0) : x + 6]
        evidence.append(float(pair[0, y, x] * local.max()))
        if mark:
            positive += 1
            a, b, c, d, u, v = mark
            hit = a <= 4 * x + 2 < c and b <= 4 * y + 2 < d
            j, i = np.unravel_index(np.argmax(pair[1]), pair[1].shape)
            near = (4 * i + 2 - u) ** 2 + (4 * j + 2 - v) ** 2 <= 16**2
            centers += int(hit)
            contacts += int(near)
            joint += int(hit and near)
    pos = np.array([bool(m) for m in marks])
    diff = np.subtract.outer(np.array(evidence)[pos], np.array(evidence)[~pos])
    return dict(
        positives=positive,
        negatives=len(marks) - positive,
        centers=centers,
        contacts=contacts,
        both=joint,
        auc=float(((diff > 0) + 0.5 * (diff == 0)).mean()),
    )


def optimize(net, opt, x, y, epoch):
    net.train()
    torch.manual_seed(1000 + epoch)
    for ids in torch.randperm(len(x), device=x.device).split(16):
        batch = x[ids]
        target = y[ids]
        dy, dx = torch.randint(-2, 3, (2,)).tolist()
        # Translate heatmaps and input together, zero-fill the newly exposed margins.
        batch = shift(batch, dy * 4, dx * 4, -1)
        target = shift(target, dy, dx, 0)
        gain = 0.75 + 0.5 * torch.rand(len(ids), 1, 1, 1, device=x.device)
        batch = ((batch + 1) * gain - 1 + 0.035 * torch.randn_like(batch)).clamp(-1, 1)
        logits = net(batch)
        loss = F.binary_cross_entropy_with_logits(logits, target, weight=1 + 30 * target)
        if not torch.isfinite(loss):
            raise ValueError("nonfinite loss")
        opt.zero_grad(set_to_none=True)
        loss.backward()
        opt.step()


def shift(t, y, x, value):
    out = t.roll((y, x), dims=(2, 3))
    if y:
        out[:, :, slice(0, y) if y > 0 else slice(y, None), :] = value
    if x:
        out[:, :, :, slice(0, x) if x > 0 else slice(x, None)] = value
    return out


def run(root, epochs):
    torch.manual_seed(120)
    cv2.setNumThreads(1)
    rows = checked(root)
    folder = root / "pilot-roi"
    ck = folder / "locator.pt"
    digest = hashlib.sha256(
        (folder / "draft.json").read_bytes() + Path(__file__).read_bytes()
    ).hexdigest()
    net = Locator().cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=0.001)
    start = 0
    if ck.exists():
        saved = torch.load(ck, weights_only=True, map_location="cpu")
        if digest != saved["digest"]:
            raise ValueError("new recipe requires a fresh run")
        net.load_state_dict(saved["net"])
        opt.load_state_dict(saved["opt"])
        start = saved["epoch"]
    if start >= epochs:
        return
    x, y, train = load(root, rows, "train")
    u, _, val = load(root, rows, "val")
    for epoch in range(start, epochs):
        optimize(net, opt, x, y, epoch)
        if (epoch + 1) % 5 == 0 or epoch == epochs - 1:
            net.eval()
            with torch.no_grad():
                report = {"epoch": epoch + 1}
                for group, t, m in [("train", x, train), ("val", u, val)]:
                    maps = torch.cat([net(b).sigmoid() for b in t.split(16)]).cpu().numpy()
                    report[group] = measure(maps, m)
            print(report, flush=True)
            (folder / f"result-{epoch + 1}.json").write_text(json.dumps(report))
            torch.save(
                dict(net=net.state_dict(), opt=opt.state_dict(), digest=digest, epoch=epoch + 1),
                ck.with_suffix(".part"),
            )
            ck.with_suffix(".part").replace(ck)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--epochs", type=int, default=25)
    args = p.parse_args()
    run(args.root, args.epochs)
