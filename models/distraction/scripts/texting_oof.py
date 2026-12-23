"""3-fold grouped train-driver OOF mining. Train rows only; no val or test."""

import hashlib
import json

import numpy as np
import torch
from texting_wide_data import OUT, group
from texting_wide_fit import build, epoch, predict

FOLDS = 3
EPOCHS = 3
SEED = 411
HARD = 0.15
TEXTING = {5, 6}
SHAPE = (192, 256)
DEST = OUT / "oof-v1"


def fingerprint(images, labels, drivers, video_ids, times):
    digest = hashlib.sha256()
    for array in (images, labels, video_ids, times):
        packed = np.ascontiguousarray(array)
        digest.update(str(packed.dtype).encode())
        digest.update(np.asarray(packed.shape, np.int64).tobytes())
        digest.update(packed.tobytes())
    for driver in np.asarray(drivers).astype(str):
        digest.update(driver.encode())
        digest.update(b"\0")
    return digest.hexdigest()


def folds(drivers):
    names = np.asarray(drivers).astype(str)
    ranked = {name: i % FOLDS for i, name in enumerate(sorted(set(names.tolist())))}
    return np.array([ranked[name] for name in names], dtype=np.int64)


def save_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    with part.open("wb") as handle:
        np.savez(handle, **arrays)
    part.replace(path)


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload), encoding="utf-8")
    part.replace(path)


def check(images, labels, drivers, video_ids, times):
    images = np.asarray(images)
    labels = np.asarray(labels)
    drivers = np.asarray(drivers).astype(str)
    video_ids = np.asarray(video_ids)
    times = np.asarray(times, dtype=float)
    n = len(images)
    if images.dtype != np.uint8 or images.shape != (n, *SHAPE) or n == 0:
        raise ValueError("images")
    if not (len(labels) == len(drivers) == len(video_ids) == len(times) == n):
        raise ValueError("length")
    if labels.shape != (n,) or not np.isin(labels, np.arange(16)).all():
        raise ValueError("labels")
    if video_ids.shape != (n,) or not np.issubdtype(video_ids.dtype, np.integer):
        raise ValueError("video_ids")
    if times.shape != (n,) or not np.isfinite(times).all():
        raise ValueError("times")
    owner = {}
    for video, driver in zip(video_ids.tolist(), drivers.tolist(), strict=True):
        if owner.setdefault(int(video), driver) != driver:
            raise ValueError("video driver")
    return images, labels.astype(np.int64), drivers, video_ids.astype(np.int64), times


def train_fold(images, grouped, train_idx):
    torch.manual_seed(SEED)
    torch.set_num_threads(3)
    torch.backends.cudnn.benchmark = True
    x = torch.from_numpy(np.ascontiguousarray(images[train_idx]))
    y = torch.from_numpy(np.ascontiguousarray(grouped[train_idx]).astype(np.int64))
    net = build(True).cuda().to(memory_format=torch.channels_last)
    counts = torch.bincount(y, minlength=8).float().clamp_min(1)
    weights = (len(y) / counts).sqrt().cuda()
    opt = torch.optim.AdamW(
        [
            dict(params=net.features.parameters(), lr=0.00035),
            dict(params=net.classifier.parameters(), lr=0.001),
        ],
        weight_decay=0.01,
    )
    sched = torch.optim.lr_scheduler.CosineAnnealingLR(opt, T_max=EPOCHS, eta_min=0.000025)
    scaler = torch.amp.GradScaler("cuda")
    for step in range(EPOCHS):
        torch.manual_seed(SEED + step)
        loss = epoch(net, opt, scaler, x, y, weights)
        sched.step()
        if not np.isfinite(loss):
            raise ValueError("nonfinite training")
    return net


def infer(net, images, idx):
    prob = predict(net, torch.from_numpy(np.ascontiguousarray(images[idx])))
    scores = np.asarray(prob[:, 1:3].sum(1), dtype=float)
    if scores.shape != (len(idx),) or not np.isfinite(scores).all():
        raise ValueError("nonfinite output")
    return scores


def load_fold(path, digest, idx):
    if not path.exists():
        return None
    with np.load(path) as saved:
        if str(saved["fingerprint"]) != digest:
            return None
        got = np.asarray(saved["idx"], dtype=np.int64)
        scores = np.asarray(saved["p"], dtype=float)
    if not np.array_equal(got, idx) or scores.shape != idx.shape:
        return None
    if not np.isfinite(scores).all():
        return None
    return scores


def summary(labels, scores):
    counts = {}
    hot = scores >= HARD
    for action in range(16):
        if action in TEXTING:
            continue
        n = int(((labels == action) & hot).sum())
        if n:
            counts[str(action)] = n
    return dict(threshold=HARD, false_positives=counts, frames=int(len(labels)))


def run(images, labels, drivers, video_ids, times):
    images, labels, drivers, video_ids, times = check(
        images, labels, drivers, video_ids, times
    )
    digest = fingerprint(images, labels, drivers, video_ids, times)
    assigned = folds(drivers)
    grouped = group(labels)
    scores = np.full(len(images), np.nan)
    DEST.mkdir(parents=True, exist_ok=True)
    for fold in range(FOLDS):
        hold = np.flatnonzero(assigned == fold)
        train_idx = np.flatnonzero(assigned != fold)
        if not len(hold) or not len(train_idx):
            raise ValueError("empty fold")
        if set(drivers[hold]) & set(drivers[train_idx]):
            raise ValueError("driver leak")
        path = DEST / f"fold-{fold}.npz"
        cached = load_fold(path, digest, hold)
        if cached is None:
            net = train_fold(images, grouped, train_idx)
            cached = infer(net, images, hold)
            save_npz(path, idx=hold, p=cached, fingerprint=np.asarray(digest))
        scores[hold] = cached
    if not np.isfinite(scores).all():
        raise ValueError("incomplete oof")
    save_npz(
        DEST / "hard.npz",
        video_ids=video_ids,
        times=times,
        labels=labels,
        p=scores,
        fold=assigned,
    )
    save_json(DEST / "summary.json", summary(labels, scores))
    return scores
