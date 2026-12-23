"""Train the spatial network from reviewed Drive&Act labels only, never action proxies."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import torch
from texting_review import letterbox, samples
from texting_spatial import Spatial, objective


def verified(folder, split):
    data = json.loads((folder / "index.json").read_text())
    allowed = {f"{f}:{e}:{t}" for f, e, t, _ in samples(data, split)}
    labels = folder / f"{split}-review.json"
    if not labels.exists():
        return [], len(allowed)
    rows = json.loads(labels.read_text())
    if not set(rows).issubset(allowed):
        raise ValueError("labels outside registered split")
    pairs = [(k, r) for k, r in rows.items() if r.get("usable") is not None]
    return pairs, len(allowed)


def batches(folder, pairs, seed):
    rng = np.random.default_rng(seed)
    # Keep only the active batch in memory. Decode approved sources locally.
    for start in range(0, len(pairs), 16):
        block = pairs[start : start + 16]
        images = []
        labels = []
        for key, row in block:
            name, _, t = key.rsplit(":", 2)
            cap = cv2.VideoCapture(str(folder / name))
            try:
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(t))
                ok, img = cap.read()
                if not ok:
                    raise ValueError("missing labeled source")
                gray = letterbox(cv2.cvtColor(img, cv2.COLOR_BGR2GRAY), 256)
                x = (gray.astype(np.float32) - 127.5) / 127.5
                if seed is not None:
                    x = (x * rng.uniform(0.8, 1.2) + rng.normal(0, 0.02, x.shape)).clip(-1, 1)
                images.append(x.astype(np.float32))
                labels.append(row)
            finally:
                cap.release()
        yield torch.from_numpy(np.stack(images))[:, None].cuda(), labels


def available(rows):
    return any(
        r.get("phone") and r.get("contact") and r.get("interaction") is True for _, r in rows
    ) and any(r.get("phone") == [] for _, r in rows)


def fit(folder, epochs):
    train, n = verified(folder, "train")
    val, m = verified(folder, "val")
    print("reviewed usable or rejected", len(train), "/", n, "and", len(val), "/", m)
    if not epochs:
        return
    if not all(available(rows) for rows in (train, val)):
        raise ValueError("need reviewed positive contacts and confirmed negatives in each split")
    torch.manual_seed(120)
    net = Spatial().cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=0.0003)
    fingerprint = hashlib.sha256(json.dumps([train, val], sort_keys=True).encode()).hexdigest()
    ck = folder / "spatial.pt"
    start = 0
    if ck.exists():
        saved = torch.load(ck, weights_only=True, map_location="cpu")
        if saved["key"] != fingerprint:
            raise ValueError("review set changed, preserve old checkpoint")
        net.load_state_dict(saved["model"])
        opt.load_state_dict(saved["opt"])
        start = saved["epoch"]
    for epoch in range(start, epochs):
        net.train()
        order = np.random.default_rng(epoch).permutation(len(train))
        for x, labels in batches(folder, [train[i] for i in order], epoch):
            loss = objective(net(x), labels)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite loss")
            opt.zero_grad(set_to_none=True)
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            losses = [float(objective(net(x), labels)) for x, labels in batches(folder, val, None)]
        print(epoch + 1, "validation batch loss", np.mean(losses), flush=True)
        torch.save(
            dict(model=net.state_dict(), opt=opt.state_dict(), key=fingerprint, epoch=epoch + 1),
            ck.with_suffix(".part"),
        )
        ck.with_suffix(".part").replace(ck)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    p.add_argument("--epochs", type=int, default=0)
    args = p.parse_args()
    fit(args.folder, args.epochs)
