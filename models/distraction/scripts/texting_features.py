"""Laptop extraction of anonymous spatial statistics on public development videos."""

import argparse
import hashlib
import json
import subprocess
import zipfile
from pathlib import Path

import cv2
import numpy as np
import torch
from texting_pilot import Locator
from torch.nn import functional as F


class Evidence(Locator):
    """Same encoder. Expose descriptors of the strongest object and the whole work area."""

    def forward(self, x):
        taps = []
        for i, block in enumerate(self.encoder):
            x = block(x)
            if i in {1, 3, 8}:
                taps.append(x)
        fine, medium, coarse = [layer(t) for layer, t in zip(self.project, taps, strict=True)]
        fmap = fine + F.interpolate(medium, scale_factor=2, mode="nearest")
        fmap = fmap + F.interpolate(coarse, scale_factor=4, mode="nearest")
        maps = self.head(fmap).sigmoid()
        phone = maps[:, :1]
        hand = F.max_pool2d(maps[:, 1:], 11, stride=1, padding=5)
        joint = (phone * hand).sqrt()
        # Keep the global peak and the spatial distribution, including weak positives.
        weights = joint.pow(6)
        weights = weights / (weights.sum((2, 3), keepdim=True) + 1e-6)
        peak = torch.cat([maps, joint], dim=1)
        return torch.cat(
            [
                peak.amax((2, 3)),
                peak.mean((2, 3)),
                (weights * fmap).sum((2, 3)),
                x.mean((2, 3)),
                x.amax((2, 3)),
            ],
            dim=1,
        )


def rows(video, n):
    labels = np.full(n, -1, np.int16)
    for event in video["events"].values():
        for a, b in event["spans"]:
            if not 0 <= a < b <= n + 1 or (labels[a:b] >= 0).any():
                raise ValueError("ambiguous label")
            labels[a:b] = int(event["activity"] == "interacting_with_phone")
    return labels


def extract(file, step, net):
    # Drop the upper frame in the decoder. Only aggregate neural features leave RAM.
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-threads",
        "5",
        "-i",
        str(file),
        "-vf",
        f"select='not(mod(n,{step}))',crop=800:544:400:480,format=gray",
        "-fps_mode",
        "passthrough",
        "-an",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    clahe = cv2.createCLAHE(clipLimit=2, tileGridSize=(4, 4))
    chunks = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as run:
        while True:
            raw = run.stdout.read(32 * 800 * 544)
            if not raw:
                break
            frames = np.frombuffer(raw, np.uint8).reshape(-1, 544, 800)
            views = [
                clahe.apply(cv2.resize(f, (256, 174), interpolation=cv2.INTER_AREA)) for f in frames
            ]
            x = torch.from_numpy(np.stack(views)).cuda().float()[:, None] / 127.5 - 1
            chunks.append(net(F.pad(x, (0, 0, 0, 2), value=-1)).cpu().numpy())
        if run.wait():
            raise ValueError("decode failed")
    return np.concatenate(chunks)


@torch.no_grad()
def run(root):
    torch.backends.cudnn.allow_tf32 = False
    cv2.setNumThreads(1)
    ck = root / "pilot-roi/calibrated.pt"
    folder = root / "context"
    folder.mkdir(exist_ok=True)
    tag = hashlib.sha256(ck.read_bytes() + Path(__file__).read_bytes()).hexdigest()
    net = Evidence().cuda().eval()
    net.load_state_dict(torch.load(ck, map_location="cpu", weights_only=True))
    data = json.loads((root / "index.json").read_text())
    with zipfile.ZipFile(root / "inner_mirror.zip") as z:
        for i, (name, v) in enumerate(data.items()):
            if v["split"] not in {"train", "val"}:
                continue
            out = folder / (Path(name).stem + ".npz")
            if out.exists():
                with np.load(out) as prev:
                    if prev["tag"].item() != tag:
                        raise ValueError("feature recipe changed")
                continue
            step = 9 if v["split"] == "train" else 3
            stamps = np.fromstring(z.read(name[:-3] + "timestamps").decode(), sep=" ")
            stamps -= stamps[0]
            y = rows(v, len(stamps))
            x = extract(root / name, step, net)
            if not np.isfinite(x).all() or len(y[::step]) != len(x):
                raise ValueError(f"unaligned clock {name}: {len(x)} vs {len(y[::step])}")
            with out.with_suffix(".part").open("wb") as f:
                np.savez(f, x=x, y=y[::step], time=stamps[::step], tag=tag)
            out.with_suffix(".part").replace(out)
            print(i, v["split"], len(x), int((y[::step] == 1).sum()), flush=True)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    run(p.parse_args().root)
