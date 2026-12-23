"""Night IR fit with a 1x float32 texting-vs-rest BCE auxiliary. No held-out scoring.

Reuses texting_night_fit.run with DEST=OUT/night-dev/aux-v1 and a replacement
epoch. Training schedule, augment, export, driver folds and the 16-way head
stay on the night-fit path. Restores DEST and epoch in finally.
"""

import argparse

import texting_night_fit as fit
import torch
from texting_wide_data import OUT
from texting_wide_fit import prepare
from torch.nn import functional as F

DEST = OUT / "night-dev" / "aux-v1"
POS_WEIGHT = 4.0
TEXTING = (4, 5)
KEYS = ("DEST", "epoch")


def margin(logits):
    z = logits.float()
    pos = torch.logsumexp(z[:, 4:6], dim=1)
    other = torch.cat((z[:, :4], z[:, 6:]), dim=1)
    return pos - torch.logsumexp(other, dim=1)


def targets(y):
    y = torch.as_tensor(y)
    return ((y == TEXTING[0]) | (y == TEXTING[1])).to(dtype=torch.float32)


def aux_loss(logits, y):
    score = margin(logits)
    want = targets(y).to(device=score.device)
    weight = torch.tensor(POS_WEIGHT, dtype=torch.float32, device=score.device)
    return F.binary_cross_entropy_with_logits(score, want, pos_weight=weight)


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
            logits = net(batch)
            ce = F.cross_entropy(logits, target, weight=weights, label_smoothing=0.02)
        loss = ce.float() + aux_loss(logits, target)
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.detach())
    return float(torch.stack(losses).mean())


def run(fold=None):
    saved = {key: getattr(fit, key) for key in KEYS}
    try:
        fit.DEST = DEST
        fit.epoch = epoch
        return fit.run(fold)
    finally:
        for key, value in saved.items():
            setattr(fit, key, value)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fold", type=int)
    run(parser.parse_args().fold)


if __name__ == "__main__":
    main()
