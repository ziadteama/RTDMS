"""Research control only. Fresh lower-cabin SynDD crops, never runtime or test data."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import torch
from torch import nn
from torchvision.models import mobilenet_v3_small


def model():
    net = mobilenet_v3_small(weights=None, num_classes=2)
    net.features[0][0] = nn.Conv2d(1, 16, 3, 2, 1, bias=False)
    return net


def load(root, data, split, limit=None):
    if split not in {"train", "val"}:
        raise ValueError("locked")
    x, y, groups = [], [], []
    videos = [(name, v) for name, v in data["videos"].items() if v["split"] == split]
    for name, v in videos[:limit]:
        with np.load(root / split / (name + ".npz")) as saved:
            events = np.array(v["events"])
            assigned = events[saved["event"]]
            times = saved["t"]
            mask = (times >= assigned[:, 0] + 0.5) & (times < assigned[:, 1] - 0.5)
            labels = np.isin(assigned[mask, 2], [5, 6])
            x.append(saved["gray"][mask])
            y.append(labels)
            groups.extend([v["driver"]] * len(labels))
    return (
        torch.from_numpy(np.concatenate(x))[:, None],
        torch.from_numpy(np.concatenate(y)).long(),
        set(groups),
    )


def batch(x):
    return (x.float() - 127.5) / 127.5


def train(args):
    torch.manual_seed(120)
    device = "cuda"
    text = (args.root / "manifest.json").read_bytes()
    data = json.loads(text)
    x, y, drivers = load(args.root, data, "train", args.limit)
    if args.limit:
        val = None
    else:
        u, v, others = load(args.root, data, "val")
        if drivers & others:
            raise ValueError("driver overlap")
        val = (u, v)
    if not y.any() or y.all():
        raise ValueError("need both labels")
    dest = args.root / ("pilot" if args.limit else "control")
    dest.mkdir(exist_ok=True)
    key = hashlib.sha256(text + Path(__file__).read_bytes() + str(args.limit).encode()).hexdigest()
    ck = dest / "checkpoint.pt"
    net = model().to(device)
    opt = torch.optim.AdamW(net.parameters(), lr=0.0003)
    start = 0
    if ck.exists():
        state = torch.load(ck, map_location="cpu", weights_only=True)
        if state["key"] != key:
            raise ValueError("run settings changed")
        net.load_state_dict(state["network"])
        opt.load_state_dict(state["optimizer"])
        start = state["epoch"]
    print("training frames", len(y), "positives", int(y.sum()), "drivers", len(drivers), flush=True)
    weights = (len(y) / torch.bincount(y).float()).to(device)
    for epoch in range(start, args.epochs):
        torch.manual_seed(120 + epoch)
        net.train()
        errors = []
        for ids in torch.randperm(len(y)).split(64):
            if len(ids) < 2:
                continue
            images = batch(x[ids].to(device))
            images = (
                images * (0.8 + 0.4 * torch.rand(len(ids), 1, 1, 1, device=device))
                + torch.randn_like(images) * 0.03
            ).clamp(-1, 1)
            opt.zero_grad(set_to_none=True)
            loss = nn.functional.cross_entropy(net(images), y[ids].to(device), weight=weights)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite training")
            loss.backward()
            opt.step()
            errors.append(loss.item())
        report = dict(epoch=epoch + 1, train_loss=float(np.mean(errors)))
        if val is not None:
            net.eval()
            with torch.no_grad():
                pred = torch.cat([net(batch(b.to(device))).argmax(1).cpu() for b in u.split(128)])
            report["val_frame_tn_fp_fn_tp"] = torch.bincount(2 * v + pred, minlength=4).tolist()
        print(report, flush=True)
        torch.save(
            dict(
                key=key,
                epoch=epoch + 1,
                network=net.state_dict(),
                optimizer=opt.state_dict(),
                report=report,
            ),
            ck.with_suffix(".part"),
        )
        ck.with_suffix(".part").replace(ck)
        (dest / f"epoch-{epoch + 1}.json").write_text(json.dumps(report))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--limit", type=int, help="training videos for an unscored smoke test")
    p.add_argument("--epochs", type=int, default=1)
    train(p.parse_args())
