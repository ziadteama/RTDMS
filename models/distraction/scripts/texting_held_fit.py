"""Auxiliary held-object discrimination. Offline training only, no image cache."""

import hashlib
import json
import re
from concurrent.futures import ThreadPoolExecutor
from urllib.request import urlopen

import cv2
import numpy as np
from texting_hold_index import ROOT


def crop(gray, box):
    x, y, u, v = box
    side = int(round(max(u - x, v - y) * 2))
    if side < 2:
        raise ValueError("invalid box")
    roi = cv2.getRectSubPix(gray, (side, side), ((x + u) / 2, (y + v) / 2))
    return cv2.resize(roi, (160, 160), interpolation=cv2.INTER_AREA)


def fetch(job):
    name, rows = job
    if not re.fullmatch(r"COCO_train2014_[0-9]{12}\.jpg", name):
        raise ValueError("unexpected image")
    url = "https://s3.amazonaws.com/images.cocodataset.org/train2014/" + name
    for _ in range(2):
        try:
            with urlopen(url, timeout=15) as r:
                gray = cv2.imdecode(np.frombuffer(r.read(8000000), np.uint8), cv2.IMREAD_GRAYSCALE)
            if gray is not None:
                return [crop(gray, r["box"]) for r in rows]
        except OSError:
            continue
    return []


def partition(name):
    return int(hashlib.sha256(name.encode()).hexdigest()[:8], 16) % 5 == 0


def groups(rows):
    jobs = {}
    for row in rows:
        if row["label"] in {"held_phone", "held_cup", "held_remote", "held_bottle", "held_book"}:
            jobs.setdefault(row["image"], []).append(row)
    return jobs


def train():
    import onnxruntime as ort
    import torch
    from torch import nn
    from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small

    torch.manual_seed(411)
    torch.set_num_threads(2)
    cv2.setNumThreads(1)
    jobs = groups(json.loads((ROOT / "pairs.json").read_text()))
    xs, ys, val, missing = [], [], [], []
    with ThreadPoolExecutor(6) as pool:
        for i, ((name, rows), crops) in enumerate(
            zip(jobs.items(), pool.map(fetch, jobs.items()), strict=True)
        ):
            if not crops:
                missing.append(name)
                continue
            for row, image in zip(rows, crops, strict=True):
                xs.append(image)
                ys.append(int(row["label"] == "held_phone"))
                val.append(partition(name))
            if i % 50 == 0:
                print(i, len(xs), len(missing), flush=True)
    if len(missing) > len(jobs) * 0.05:
        raise ValueError(f"download coverage {len(missing)} failures")
    device = "cuda" if torch.cuda.is_available() else "cpu"
    base = mobilenet_v3_small(weights=MobileNet_V3_Small_Weights.DEFAULT)
    net = nn.Sequential(base.features, base.avgpool, nn.Flatten()).eval().to(device)
    x = (
        torch.tensor(np.stack(xs)[:, None], device=device, dtype=torch.float32) / 255 - 0.45
    ) / 0.225
    x = x.expand(-1, 3, -1, -1)
    y = torch.tensor(ys, device=device)
    mask = torch.tensor(val, device=device)
    with torch.no_grad():
        z = torch.cat([net(b) for b in x.split(32)])
    head = nn.Linear(z.shape[1], 2).to(device)
    opt = torch.optim.AdamW(head.parameters(), lr=0.003)
    for _ in range(40):
        opt.zero_grad()
        loss = nn.functional.cross_entropy(head(z[~mask]), y[~mask])
        loss.backward()
        opt.step()
    model = nn.Sequential(net, head, nn.Softmax(dim=1)).eval().cpu()
    sample = x[:1].cpu().contiguous()
    file = ROOT / "held-object.onnx"
    torch.onnx.export(
        model, sample, str(file), input_names=["gray3"], opset_version=17, dynamo=False
    )
    session = ort.InferenceSession(str(file), providers=["CPUExecutionProvider"])
    pred = session.run(None, {"gray3": sample.numpy()})[0]
    np.testing.assert_allclose(pred, model(sample).detach().numpy(), atol=1e-4)
    with torch.no_grad():
        out = head(z[mask].cpu()).argmax(1)
    truth = y[mask].cpu()
    result = dict(
        train=int((~mask).sum()),
        validation=int(mask.sum()),
        missing=missing,
        matrix=torch.bincount(2 * truth + out, minlength=4).reshape(2, 2).tolist(),
        sha256=hashlib.sha256(file.read_bytes()).hexdigest(),
    )
    (ROOT / "held-object.json").write_text(json.dumps(result))
    print(result)


if __name__ == "__main__":
    train()
