"""Fit cheap interaction readout. Separate drivers when choosing the head, seal test."""

import argparse
import hashlib
import json
import zipfile
from pathlib import Path

import numpy as np
import torch
from texting_events import summarize
from texting_mirror_replay import score
from torch.nn import functional as F


def read(root, split):
    if split not in {"train", "val"}:
        raise ValueError("test split locked")
    data = json.loads((root / "index.json").read_text())
    groups = {}
    for v in data.values():
        if groups.setdefault(v["driver"], v["split"]) != v["split"]:
            raise ValueError("driver overlap")
    for name, v in data.items():
        if v["split"] == split:
            with np.load(root / "context" / (Path(name).stem + ".npz")) as a:
                yield name, v, a["x"], a["y"], a["time"], a["tag"].item()


def fit(x, y, reg):
    if not ((y == 1).any() and (y == 0).any() and ((y == 0) | (y == 1)).all()):
        raise ValueError("need both known classes")
    center = x.mean(0)
    scale = x.std(0).clamp_min(0.0001)
    z = ((x - center) / scale).clamp(-6, 6)
    w = torch.zeros(z.size(1) + 1, requires_grad=True)
    opt = torch.optim.LBFGS([w], max_iter=60, line_search_fn="strong_wolfe")
    weights = torch.where(y == 1, 0.5 / y.sum(), 0.5 / (len(y) - y.sum()))

    def closure():
        opt.zero_grad()
        loss = F.binary_cross_entropy_with_logits(
            z @ w[:-1] + w[-1], y, weight=weights, reduction="sum"
        )
        loss = loss + reg * w[:-1].square().sum()
        loss.backward()
        return loss

    opt.step(closure)
    return dict(center=center.tolist(), scale=scale.tolist(), weight=w.detach().tolist(), reg=reg)


def predict(x, params):
    z = np.clip((x - np.array(params["center"])) / np.array(params["scale"]), -6, 6)
    w = np.array(params["weight"])
    return 1 / (1 + np.exp(-np.clip(z @ w[:-1] + w[-1], -40, 40)))


def select(x, y, groups):
    # Only the readout is cross-fitted. The pilot encoder has seen training subjects.
    people = np.unique(groups)
    if len(people) < 5:
        raise ValueError("too few training subjects")
    results = []
    for reg in (0.001, 0.01, 0.1):
        oof = np.zeros(len(y))
        for fold in range(5):
            held = np.isin(groups, people[fold::5])
            head = fit(x[~held], y[~held], reg)
            oof[held] = predict(x[held].numpy(), head)
        high = float(np.quantile(oof[y.numpy() == 0], 0.995))
        tpr = float((oof[y.numpy() == 1] >= high).mean())
        results.append(dict(reg=reg, high=high, tpr=tpr))
    best = max(results, key=lambda r: r["tpr"])
    return {**fit(x, y, best["reg"]), "high": best["high"], "folds": results}


def train(root):
    torch.set_num_threads(3)
    arrays, labels, subjects, tags = [], [], [], set()
    for _, video, x, y, _, tag in read(root, "train"):
        keep = y >= 0
        arrays.append(x[keep])
        labels.append(y[keep])
        subjects.extend([video["driver"]] * int(keep.sum()))
        tags.add(tag)
    if len(tags) != 1:
        raise ValueError("inconsistent feature recipes")
    x = torch.from_numpy(np.concatenate(arrays))
    y = torch.from_numpy(np.concatenate(labels)).float()
    params = select(x, y, np.array(subjects))
    params.update(tag=tags.pop(), samples=len(y), positive=int(y.sum()))
    print(params["folds"], params["high"], len(y), int(y.sum()), flush=True)
    (root / "context/head.json").write_text(json.dumps(params))


def evaluate(root):
    path = root / "context/head.json"
    params = json.loads(path.read_text())
    threshold = params["high"]
    groups = {"joint": [], "learned": [], "combined": []}
    with zipfile.ZipFile(root / "inner_mirror.zip") as archive:
        for name, video, x, _, times, tag in read(root, "val"):
            if tag != params["tag"]:
                raise ValueError("feature drift")
            stamps = np.fromstring(archive.read(name[:-3] + "timestamps").decode(), sep=" ")
            stamps -= stamps[0]
            if not np.allclose(stamps[::3], times, rtol=0, atol=0.00001):
                raise ValueError("clock drift")
            stamps = np.append(stamps, stamps[-1] + np.median(np.diff(stamps)))
            learned = predict(x, params)
            # The learned head may only start a combined run with some direct support.
            for key, p, h in (
                ("joint", x[:, 2], 0.75),
                ("learned", learned, threshold),
                ("combined", np.where(x[:, 2] >= 0.25, learned, 0), threshold),
            ):
                trace = list(zip(range(0, len(stamps) - 1, 3), p.tolist(), strict=True))
                events = score(video, stamps, trace, h)
                groups[key].extend(dict(**r, driver=video["driver"]) for r in events)
    report = {"head": hashlib.sha256(path.read_bytes()).hexdigest(), "threshold": threshold}
    for key, rows in groups.items():
        report[key] = dict(
            stats=summarize(rows),
            by_driver=[
                summarize([r for r in rows if r["driver"] == d])
                for d in sorted({r["driver"] for r in rows})
            ],
            false=[r["action"] for r in rows if not r["positive"] for _ in range(r["alerts"])],
        )
        print(key, report[key]["stats"])
    (root / "context/development.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("mode", choices=["train", "evaluate"])
    args = p.parse_args()
    (train if args.mode == "train" else evaluate)(args.root)
