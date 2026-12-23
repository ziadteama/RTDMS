"""Laptop-only fine-tuning on fresh, wide SynDD mirror crops, no RTDMS checkpoint reuse."""

import hashlib
import json

import numpy as np
import torch
from texting_wide_data import OUT, load
from torch import nn
from torch.nn import functional as F
from torchvision.models import mobilenet_v3_small


def build(pretrained=False):
    model = mobilenet_v3_small(weights=None)
    if pretrained:
        file = OUT / "imagenet.pth"
        if (
            hashlib.sha256(file.read_bytes()).hexdigest()
            != "047dcff4addef86ea5bc2eff13c9614dc11f47ab1160d0a71a25e7db994f4e1f"
        ):
            raise ValueError("unexpected ImageNet weights")
        model.load_state_dict(torch.load(file, weights_only=True, map_location="cpu"))
    stem = nn.Conv2d(1, 16, 3, 2, 1, bias=False)
    with torch.no_grad():
        stem.weight.copy_(model.features[0][0].weight.sum(1, keepdim=True))
    model.features[0][0] = stem
    model.classifier[-1] = nn.Linear(1024, 8)
    return model


def prepare(x, augment=False):
    a = x.float()[:, None] / 255.0
    if augment:

        def rand():
            return torch.rand(len(a), device=a.device) * 2 - 1

        scale = 1 + 0.085 * rand()
        skew = 0.045 * rand()
        theta = torch.stack([scale, skew, 0.06 * rand(), -skew, scale, 0.06 * rand()], dim=1).view(
            -1, 2, 3
        )
        grid = F.affine_grid(theta, a.shape, align_corners=False)
        a = F.grid_sample(a, grid, padding_mode="border", align_corners=False)
        a = a * (1 + 0.22 * rand()[:, None, None, None]) + 0.09 * rand()[:, None, None, None]
        a = (a + 0.02 * torch.randn_like(a)).clamp(0, 1)
    return ((a - 0.45) / 0.225).contiguous(memory_format=torch.channels_last)


@torch.inference_mode()
def predict(net, x):
    net.eval()
    return torch.cat([net(prepare(b.cuda())).softmax(1).cpu() for b in x.split(96)]).numpy()


def metrics(y, prob):
    positive = (y == 1) | (y == 2)
    scores = prob[:, 1:3].sum(1)
    cut = float(np.quantile(scores[~positive], 0.99))
    pred = scores >= 0.5
    return dict(
        tpr_at_one_percent=float((scores[positive] >= cut).mean()),
        cutoff=cut,
        confusion=np.bincount(2 * positive.astype(int) + pred, minlength=4).tolist(),
        right=float(pred[y == 1].mean()),
        left=float(pred[y == 2].mean()),
    )


def epoch(net, opt, scaler, x, y, weights):
    net.train()
    losses = []
    for idx in torch.randperm(len(x)).split(80):
        if len(idx) < 2:
            continue
        batch = prepare(x[idx].cuda(), True)
        target = y[idx].cuda()
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            loss = F.cross_entropy(net(batch), target, weight=weights, label_smoothing=0.02)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.detach())
    return float(torch.stack(losses).mean())


def fit(training, validation):
    torch.manual_seed(411)
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark = True
    x, y = map(torch.from_numpy, training)
    u = np.asarray(validation[0])
    v = validation[1]
    print("train", len(x), torch.bincount(y).tolist(), "val", len(v), flush=True)
    net = build(True).cuda().to(memory_format=torch.channels_last)
    weights = (len(y) / torch.bincount(y).float()).sqrt().cuda()
    opt = torch.optim.AdamW(
        [
            dict(params=net.features.parameters(), lr=0.00035),
            dict(params=net.classifier.parameters(), lr=0.001),
        ],
        weight_decay=0.01,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=9, eta_min=0.000025)
    scaler = torch.amp.GradScaler("cuda")
    ck = OUT / "training.pt"
    start, best = 0, -1
    if ck.exists():
        saved = torch.load(ck, weights_only=True, map_location="cpu")
        net.load_state_dict(saved["net"])
        opt.load_state_dict(saved["opt"])
        sched.load_state_dict(saved["sched"])
        scaler.load_state_dict(saved["scaler"])
        start, best = saved["epoch"], saved["best"]
    for i in range(start, 9):
        torch.manual_seed(411 + i)
        loss = epoch(net, opt, scaler, x, y, weights)
        sched.step()
        p = predict(net, torch.from_numpy(u))
        stats = metrics(v, p)
        if not np.isfinite(loss) or not np.isfinite(p).all():
            raise ValueError("nonfinite training")
        report = dict(epoch=i + 1, loss=loss, **stats)
        print(report, flush=True)
        (OUT / f"epoch-{i + 1}.json").write_text(json.dumps(report))
        if stats["tpr_at_one_percent"] > best:
            best = stats["tpr_at_one_percent"]
            torch.save(dict(net=net.state_dict(), report=report), OUT / "best.part")
            (OUT / "best.part").replace(OUT / "best.pt")
        torch.save(
            dict(
                net=net.state_dict(),
                opt=opt.state_dict(),
                scaler=scaler.state_dict(),
                sched=sched.state_dict(),
                epoch=i + 1,
                best=best,
            ),
            ck.with_suffix(".part"),
        )
        ck.with_suffix(".part").replace(ck)


if __name__ == "__main__":
    fit(load("train"), load("val"))
