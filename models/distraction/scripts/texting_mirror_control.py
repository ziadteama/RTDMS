"""Fresh Drive&Act image control. Proxy interaction labels only. Keep pixels in RAM."""

import argparse
import json
import subprocess
import zipfile
from pathlib import Path

import numpy as np
import torch
from texting_control import batch, model
from texting_raw import targets


def source(root, archive, name):
    file = root / name
    if not file.resolve().is_relative_to(root.resolve()):
        raise ValueError("unsafe source name")
    if not file.exists():
        file.parent.mkdir(parents=True, exist_ok=True)
        temp = file.with_suffix(".part")
        temp.write_bytes(archive.read(name))
        temp.replace(file)
    return file


def decode(root, archive, name, info):
    stamps = np.fromstring(archive.read(name[:-3] + "timestamps").decode(), sep=" ")
    if not np.all(np.diff(stamps) > 0):
        raise ValueError("reversed camera clock")
    file = source(root, archive, name)
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-xerror",
        "-v",
        "error",
        "-threads",
        "5",
        "-i",
        str(file),
        "-an",
        "-vf",
        "select='not(mod(n,30))',scale=224:179:flags=area,pad=224:224:0:22,format=gray",
        "-fps_mode",
        "passthrough",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    images = np.frombuffer(raw, np.uint8).reshape(-1, 224, 224)
    ids = np.arange(len(images)) * 30
    if abs(len(stamps) - len(images) * 30) > 30:
        raise ValueError("frame count mismatch")
    spans = [(a, b, e["activity"]) for e in info["events"].values() for a, b in e["spans"]]
    which = targets(spans, ids)
    keep = which >= 0
    y = np.array([spans[i][2] == "interacting_with_phone" for i in which[keep]])
    return images[keep], y


def load(root):
    data = json.loads((root / "index.json").read_text())
    with zipfile.ZipFile(root / "inner_mirror.zip") as archive:
        for split in ["train", "val"]:
            images, labels = [], []
            for name, info in data.items():
                if info["split"] != split:
                    continue
                x, y = decode(root, archive, name, info)
                images.append(x)
                labels.append(y)
                print(split, len(images), len(y), int(y.sum()), flush=True)
            yield (
                torch.from_numpy(np.concatenate(images))[:, None],
                torch.from_numpy(np.concatenate(labels)).long(),
            )


def run(root, epochs):
    torch.set_num_threads(2)
    torch.manual_seed(120)
    net = model().cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=0.0003)
    ck = root / "mirror_control.pt"
    start = 0
    if ck.exists():
        prior = torch.load(ck, weights_only=True, map_location="cpu")
        start = prior["epoch"]
        opt.load_state_dict(prior["opt"])
        net.load_state_dict(prior["model"])
    if start >= epochs:
        return
    (x, y), (u, v) = load(root)
    weights = (len(y) / torch.bincount(y).float()).cuda()
    for epoch in range(start, epochs):
        torch.manual_seed(120 + epoch)
        net.train()
        for ids in torch.randperm(len(y)).split(64):
            if len(ids) < 2:
                continue
            inputs = batch(x[ids].cuda())
            inputs = (inputs + torch.randn_like(inputs) * 0.03).clamp(-1, 1)
            opt.zero_grad(set_to_none=True)
            loss = torch.nn.functional.cross_entropy(net(inputs), y[ids].cuda(), weight=weights)
            if not torch.isfinite(loss):
                raise ValueError("nonfinite loss")
            loss.backward()
            opt.step()
        net.eval()
        with torch.no_grad():
            pred = torch.cat([net(batch(b.cuda())).argmax(1).cpu() for b in u.split(64)])
        report = dict(
            epoch=epoch + 1,
            train_frames=len(y),
            train_positive=int(y.sum()),
            validation_tn_fp_fn_tp=torch.bincount(2 * v + pred, minlength=4).tolist(),
        )
        torch.save(
            dict(model=net.state_dict(), opt=opt.state_dict(), epoch=epoch + 1),
            ck.with_suffix(".part"),
        )
        ck.with_suffix(".part").replace(ck)
        (root / f"control-{epoch + 1}.json").write_text(json.dumps(report))
        print(report, flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--epochs", type=int, default=5)
    args = p.parse_args()
    run(args.root, args.epochs)
