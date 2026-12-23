"""Offline SynDD-initialized Night training with a clip objective. Export unchanged."""

import argparse
import hashlib
from functools import partial
from itertools import groupby

import texting_night_fit as fit
import torch
from texting_night_aux import margin, targets
from texting_wide_fit import build, prepare
from torch.nn import functional as F

CHECKPOINT = fit.OUT / "mined-v1/base/final.pt"
SHA = "44897f653e79559025b5ce8c6d900c2ae6ae6c0fabaeabf11ddba7e4d7a5aeef"
DEST = fit.OUT / "night-dev/runloss-v1"
AUX_WEIGHT = 0.5


def transfer(pretrained):
    if not pretrained or hashlib.sha256(CHECKPOINT.read_bytes()).hexdigest() != SHA:
        raise ValueError("checkpoint")
    saved = torch.load(CHECKPOINT, weights_only=True, map_location="cpu")
    if saved["epoch"] != 5:
        raise ValueError("epoch")
    net = build(False)
    net.load_state_dict(saved["net"], strict=True)
    return net


def groups(drivers, labels):
    clips = {}
    offset = 0
    for key, rows in groupby(zip(drivers, labels, strict=True)):
        size = sum(1 for _ in rows)
        if size < 3 or key in clips:
            raise ValueError("short or fragmented clip")
        clips[key] = torch.arange(offset, offset + size)
        offset += size
    return list(clips.values())


def batches(clips):
    for order in torch.randperm(len(clips)).split(4):
        batch = []
        for i in order.tolist():
            clip = clips[i]
            start = torch.randint(len(clip) - 19, ()).item() if len(clip) > 20 else 0
            batch.append(clip[start : start + 20])
        yield batch


def peaks(scores, lengths):
    return torch.stack([part.unfold(0, 3, 1).amin(1).amax() for part in scores.split(lengths)])


def objective(logits, y, weights, lengths):
    ce = F.cross_entropy(logits.float(), y, weight=weights, label_smoothing=0.02)
    labels = torch.stack([part[0] for part in y.split(lengths)])
    score = peaks(margin(logits), lengths)
    loss = F.binary_cross_entropy_with_logits(
        score, targets(labels), pos_weight=score.new_tensor(4.0)
    )
    return ce + AUX_WEIGHT * loss


def epoch(net, opt, scaler, x, y, weights, *, clips):
    net.train()
    losses = []
    for batch in batches(clips):
        idx = torch.cat(batch)
        inputs = prepare(x[idx].cuda(), True)
        target = y[idx].cuda()
        opt.zero_grad(set_to_none=True)
        with torch.autocast("cuda", dtype=torch.float16):
            logits = net(inputs)
        loss = objective(logits, target, weights, list(map(len, batch)))
        scaler.scale(loss).backward()
        scaler.step(opt)
        scaler.update()
        losses.append(loss.detach())
    return float(torch.stack(losses).mean())


def run(fold=None):
    picks = fit.chosen(fold)
    fit.cv2.setNumThreads(1)
    images, labels, drivers = fit.load()
    saved = fit.DEST, fit.build, fit.epoch
    reports = []
    try:
        fit.DEST, fit.build = DEST, transfer
        for k in picks:
            idx, _, train, held = fit.split(drivers, k)
            x, y = images[idx], labels[idx]
            fit.class_weights(y)
            fit.epoch = partial(epoch, clips=groups(drivers[idx], y))
            net = fit.train(x, y)
            reports.append(fit.publish(net, x, k, train, held))
        return reports
    finally:
        fit.DEST, fit.build, fit.epoch = saved


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fold", type=int)
    run(parser.parse_args().fold)
