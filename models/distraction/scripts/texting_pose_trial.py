"""Offline paired arm ablation. Train with torch, replay exported scores with CPU ORT."""

import argparse
import json

import numpy as np
import onnxruntime as ort
import texting_mined_eval as cache
from dms_fusion import decide
from texting_events import summarize
from texting_raw import targets
from texting_wide_data import OUT, group, records

from rtdms_distraction.texting import Texting

ROOT = OUT / "pose-probe"
MODEL = ROOT / "arm.onnx"


def rows(split):
    for i, v in enumerate(records(split)):
        with np.load(ROOT / f"{split}-{i}.npz") as z:
            x = z["x"]
            if (
                z["source"].item() != v["file"]
                or x.shape != (len(x), 13)
                or not np.isfinite(x).all()
            ):
                raise ValueError("bad source or geometry")
            yield i, v, z, x, x[:, [5, 11]].any(1)


def session():
    return ort.InferenceSession(str(MODEL), providers=["CPUExecutionProvider"])


def train():
    import torch
    from torch import nn

    torch.set_num_threads(2)
    torch.manual_seed(411)
    data = [(x[has], group(z["y"][has])) for _, _, z, x, has in rows("train")]
    x, y = [torch.from_numpy(np.concatenate(c)) for c in zip(*data, strict=True)]
    net = nn.Sequential(
        nn.Linear(13, 64), nn.ReLU(), nn.Linear(64, 32), nn.ReLU(), nn.Linear(32, 8)
    )
    opt = torch.optim.AdamW(net.parameters(), lr=0.003)
    counts = torch.bincount(y, minlength=8)
    if not counts.all():
        raise ValueError("missing class")
    loss = nn.CrossEntropyLoss(weight=counts.float().rsqrt())
    for _ in range(30):
        for idx in torch.randperm(len(y)).split(128):
            opt.zero_grad()
            loss(net(x[idx]), y[idx]).backward()
            opt.step()
    model = nn.Sequential(net, nn.Softmax(dim=1)).eval()
    torch.onnx.export(
        model,
        x[:1],
        str(MODEL),
        input_names=["arms"],
        output_names=["prob"],
        dynamic_axes={"arms": {0: "n"}, "prob": {0: "n"}},
        opset_version=17,
        dynamo=False,
    )
    p = session().run(None, {"arms": x.numpy()})[0]
    err = float(np.max(abs(model(x).detach().numpy() - p)))
    if not err < 1e-5:
        raise ValueError("ONNX mismatch")
    print("train counts", counts.tolist(), "max error", err)


def starts(t, p, valid):
    state = Texting(high=0.25, low=0.15, dwell=0.39)
    active = False
    result = []
    for s, q, ok in zip(t, p, valid, strict=True):
        flag, value = state.step(float(s), bool(ok), (float(s), float(q), True) if ok else None)
        now = "phone texting" in decide(phone={"texting": flag, "p_texting": value}).reasons
        result.append(now and not active)
        active = now
    return np.array(result)


def events(v, t, p, valid, positive_labels=(5, 6)):
    fresh = starts(t, p, valid)
    ids = targets(v["events"], t)
    for k, (a, _, label) in enumerate(v["events"]):
        keep = ids == k
        hits = t[keep & fresh]
        yield dict(
            positive=label in positive_labels,
            alerts=len(hits),
            delay=float(hits[0] - a) if len(hits) else None,
            ticks=int(keep.sum()),
            duration=float(keep.sum() / 5),
            available=int((valid & keep).sum()),
        )


def variants(base, arm, has, valid):
    return {
        "image": (base, valid),
        "arm": (arm, has & valid),
        "paired": (np.where(has, np.sqrt(base * arm), base), valid),
    }


def replay():
    if {v["driver"] for v in records("train")} & {v["driver"] for v in records("val")}:
        raise ValueError("driver overlap")
    net = session()
    shas = {name: cache.digest(name) for name in cache.NAMES}
    scores = {}
    coverage = np.zeros((2, 2), int)
    for i, v, z, x, has in rows("val"):
        t, valid = z["t"], z["valid"].astype(bool)
        base, _ = cache.read_cache(cache.cache_path(i), v, t, shas)
        np.add.at(coverage, (valid.astype(int), has.astype(int)), 1)
        arm = np.zeros(len(t), np.float32)
        use = has & valid
        if use.any():
            arm[use] = net.run(None, {"arms": x[use]})[0][:, 1:3].sum(1)
        for name, (p, ok) in variants(base, arm, has, valid).items():
            scores.setdefault(name, []).extend(events(v, t, p, ok))
    report = {name: summarize(r) for name, r in scores.items()}
    report["rows_valid_cols_arm"] = coverage.tolist()
    report["image_sha"] = shas["base"]
    result = json.dumps(report, indent=2, allow_nan=False)
    (ROOT / "paired.json").write_text(result)
    print(result)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=["train", "replay"])
    train() if parser.parse_args().mode == "train" else replay()
