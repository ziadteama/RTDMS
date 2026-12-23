"""Train the shared phone head on train labels only.

CLI (models/distraction, PYTHONPATH=scripts):
    python scripts/texting_phone_fit.py [--root PATH] [--seed 411]

records('train') + decode(); match clocks to PATH/phone-train/v{i}.npz
(source, t, label, phone, box xyxy). Frozen features:
texting_phone_head.build(PATH/large/best.pt). Train net.head only.
Writes PATH/phone-head/epoch-{n}.pt (head state dict) and stats.json.
Resumes from the latest epoch file. No export, val, or test.
"""

import argparse
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import numpy as np
from texting_wide_data import OUT, decode, records

SEED = 411
EPOCHS = 6
BATCH = 64
LR = 0.002
WORKERS = 3
PHONE_POS = 0.25
PHONE_NEG = 0.05
HARD = 0.15
NEG_RATIO = 5
TEXTING = {5, 6}
CALLS = {2, 3}
HOLD = {2, 3, 5, 6}
CLOCK_TOL = 1e-4


def align(decode_t, shard_t, tol=CLOCK_TOL):
    decode_t = np.asarray(decode_t, dtype=float)
    shard_t = np.asarray(shard_t, dtype=float)
    if decode_t.ndim != 1 or shard_t.ndim != 1 or not len(decode_t) or not len(shard_t):
        raise ValueError("clock")
    if (len(decode_t) > 1 and np.any(np.diff(decode_t) <= 0)) or (
        len(shard_t) > 1 and np.any(np.diff(shard_t) <= 0)
    ):
        raise ValueError("clock")
    if not (np.isfinite(decode_t).all() and np.isfinite(shard_t).all()):
        raise ValueError("clock")
    index = np.empty(len(decode_t), dtype=int)
    used = set()
    for i, t in enumerate(decode_t):
        j = int(np.argmin(np.abs(shard_t - t)))
        if abs(float(shard_t[j]) - float(t)) > tol or j in used:
            raise ValueError("clock")
        used.add(j)
        index[i] = j
    return index


def load_shard(path, video, times, labels):
    with np.load(path) as shard:
        source = shard["source"].item()
        clock = np.asarray(shard["t"], dtype=float)
        label = np.asarray(shard["label"])
        phone = np.asarray(shard["phone"], dtype=float)
        box = np.asarray(shard["box"], dtype=float)
    if source != video["file"]:
        raise ValueError("source")
    if phone.shape != clock.shape or label.shape != clock.shape or box.shape != (len(clock), 4):
        raise ValueError("shape")
    if not (np.isfinite(clock).all() and np.isfinite(phone).all() and np.isfinite(box).all()):
        raise ValueError("finite")
    index = align(times, clock)
    if not np.array_equal(label[index].astype(int), np.asarray(labels).astype(int)):
        raise ValueError("label")
    return phone[index], box[index]


def candidate(label, phone):
    label = int(label)
    phone = float(phone)
    if label in TEXTING and phone >= PHONE_POS:
        return 1.0
    if label in CALLS and phone >= PHONE_POS:
        return 0.5
    if label not in HOLD and phone < PHONE_NEG:
        return -1.0
    return 0.0


def select(labels, phones, scores, seed=SEED):
    labels = np.asarray(labels).astype(int)
    phones = np.asarray(phones, dtype=float)
    scores = np.asarray(scores, dtype=float)
    if not (labels.shape == phones.shape == scores.shape):
        raise ValueError("shape")
    raw = np.array([candidate(y, p) for y, p in zip(labels, phones, strict=True)])
    pos = np.flatnonzero(raw > 0)
    neg = np.flatnonzero(raw < 0)
    hard = scores[neg] >= HARD
    weights = np.zeros(len(labels), dtype=np.float32)
    weights[pos] = raw[pos]
    weights[neg] = np.where(hard, 2.0, 1.0)
    cap = NEG_RATIO * len(pos)
    kept_neg = neg
    if cap < len(neg):
        rng = np.random.default_rng(seed)
        kept_neg = np.sort(rng.choice(neg, size=cap, replace=False))
        drop = np.setdiff1d(neg, kept_neg, assume_unique=True)
        weights[drop] = 0.0
    keep = np.flatnonzero(weights > 0)
    per_class = {int(k): int((labels[keep] == k).sum()) for k in np.unique(labels[keep])}
    stats = dict(
        counts=dict(
            frames=int(len(labels)),
            positive=int(len(pos)),
            negative=int(len(kept_neg)),
            skipped=int(len(labels) - len(pos) - len(neg)),
            kept=int(len(keep)),
            capped=int(len(neg) - len(kept_neg)),
        ),
        per_class=per_class,
        hard_negatives=int((weights[kept_neg] == 2.0).sum()) if len(kept_neg) else 0,
    )
    return keep, weights[keep], stats


def boxes_for_loss(boxes, labels, phones, keep):
    # Head loss treats an all-zero box as a negative heatmap.
    out = np.zeros((len(keep), 4), dtype=np.float32)
    for j, i in enumerate(keep):
        if candidate(labels[i], phones[i]) > 0:
            out[j] = boxes[i]
    return out


def action_score(logits):
    z = np.asarray(logits, dtype=float)
    z = z - z.max(axis=1, keepdims=True)
    p = np.exp(z)
    p /= p.sum(axis=1, keepdims=True)
    return p[:, 1:3].sum(1)


def load_video(job):
    i, video, root = job
    images, labels, times = decode(video)
    path = Path(root) / "phone-train" / f"v{i}.npz"
    # Teacher samples every second raw keyframe, before label filtering.
    with np.load(path) as shard:
        keep = align(shard["t"], times)
    phone, box = load_shard(path, video, times[keep], labels[keep])
    return images[keep], labels[keep], phone, box


def collect(root):
    videos = records("train")
    jobs = [(i, video, root) for i, video in enumerate(videos)]
    images, labels, phones, boxes = [], [], [], []
    with ThreadPoolExecutor(WORKERS) as pool:
        for i, (x, y, phone, box) in enumerate(pool.map(load_video, jobs), 1):
            images.append(x)
            labels.append(y)
            phones.append(phone)
            boxes.append(box)
            if i % 10 == 0 or i == len(videos):
                print("train", i, "/", len(videos), sum(map(len, labels)), flush=True)
    if not images:
        raise ValueError("empty train")
    return (
        np.concatenate(images),
        np.concatenate(labels),
        np.concatenate(phones),
        np.concatenate(boxes),
    )


def extract_all(net, images):
    import torch
    from texting_wide_fit import prepare

    actions, fines, coarses = [], [], []
    tensor = torch.from_numpy(np.ascontiguousarray(images))
    with torch.no_grad():
        for chunk in tensor.split(BATCH):
            logits, fine, coarse = net.extract(prepare(chunk.cuda()))
            actions.append(logits.float().cpu())
            fines.append(fine.half().cpu())
            coarses.append(coarse.half().cpu())
    return torch.cat(actions), torch.cat(fines), torch.cat(coarses)


def latest_epoch(folder):
    found = []
    for path in Path(folder).glob("epoch-*.pt"):
        try:
            found.append(int(path.stem.split("-")[1]))
        except (IndexError, ValueError):
            continue
    return max(found) if found else 0


def save_head(path, state):
    import torch

    path = Path(path)
    part = path.with_suffix(".part")
    torch.save(state, part)
    part.replace(path)


def train_head(net, fine, coarse, boxes, weights, folder, seed, start):
    import torch
    from texting_phone_head import loss as head_loss

    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    device = fine.device if fine.is_cuda else torch.device("cuda")
    head = net.head
    head.train()
    for param in head.parameters():
        param.requires_grad = True
    opt = torch.optim.AdamW(head.parameters(), lr=LR)
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS)
    for _ in range(start):
        sched.step()
    boxes = torch.as_tensor(boxes, dtype=torch.float32)
    weights = torch.as_tensor(weights, dtype=torch.float32)
    history = []
    n = len(weights)
    for epoch in range(start, EPOCHS):
        torch.manual_seed(seed + epoch)
        order = torch.randperm(n)
        losses = []
        for idx in order.split(BATCH):
            if not len(idx):
                continue
            opt.zero_grad(set_to_none=True)
            pred = head(fine[idx].float().to(device), coarse[idx].float().to(device))
            value = head_loss(pred, boxes[idx].to(device), weights[idx].to(device))
            if not torch.isfinite(value):
                raise ValueError("nonfinite training")
            value.backward()
            opt.step()
            losses.append(float(value.detach()))
        sched.step()
        report = dict(epoch=epoch + 1, loss=float(np.mean(losses)) if losses else None)
        history.append(report)
        print(report, flush=True)
        save_head(folder / f"epoch-{epoch + 1}.pt", head.state_dict())
    return history


def fit(root=None, seed=SEED):
    import torch
    from texting_phone_head import build

    root = OUT if root is None else Path(root)
    torch.manual_seed(seed)
    torch.set_num_threads(3)
    images, labels, phones, boxes = collect(root)
    net = build(root / "large" / "best.pt").cuda().eval()
    for param in net.parameters():
        param.requires_grad = False
    logits, fine, coarse = extract_all(net, images)
    del images
    scores = action_score(logits.numpy())
    keep, weights, stats = select(labels, phones, scores, seed)
    if not np.any((weights == 1.0) | (weights == 0.5)):
        raise ValueError("no positives")
    boxes = boxes_for_loss(boxes, labels, phones, keep)
    folder = root / "phone-head"
    folder.mkdir(parents=True, exist_ok=True)
    start = latest_epoch(folder)
    if start:
        saved = torch.load(folder / f"epoch-{start}.pt", weights_only=True, map_location="cpu")
        net.head.load_state_dict(saved)
    stats["seed"] = int(seed)
    stats["start"] = int(start)
    (folder / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    if start >= EPOCHS:
        return stats
    history = train_head(net, fine[keep], coarse[keep], boxes, weights, folder, seed, start)
    stats["epochs"] = history
    (folder / "stats.json").write_text(json.dumps(stats, indent=2), encoding="utf-8")
    return stats


def main(argv=None):
    parser = argparse.ArgumentParser(
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    parser.add_argument("--root", type=Path, default=None, help="wide OUT root (default OUT)")
    parser.add_argument("--seed", type=int, default=SEED, help="RNG seed (default 411)")
    args = parser.parse_args(argv)
    return fit(args.root, args.seed)


if __name__ == "__main__":
    main()
