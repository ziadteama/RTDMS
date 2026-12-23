"""Offline SynDD arm vectors only. Optional arguments are split start stop step."""

import hashlib
import sys

import cv2
import numpy as np
from texting_arm_features import ArmFeatures
from texting_mirror_clips import windows
from texting_wide_data import OUT, clean, records
from texting_wide_masks import stream

cv2.setNumThreads(1)
root = OUT / "pose-probe"
model = root / "yolo26n-pose.onnx"
assert (
    hashlib.sha256(model.read_bytes()).hexdigest()
    == "df718ddc6b76a75b7b25994156d0d53ea539f63434a6dffe39b48355a0079141"
)
net = ArmFeatures(model)


def extract(images):
    x = np.zeros((len(images), 13), np.float32)
    for j, im in enumerate(images):
        row = net.extract(im)
        if row is not None:
            x[j] = row
    return x


assert not {v["driver"] for v in records("train")} & {v["driver"] for v in records("val")}

for split in ["train", "val"]:
    for i, v in enumerate(records(split)):
        if len(sys.argv) > 1 and (split != sys.argv[1] or i not in range(*map(int, sys.argv[2:]))):
            continue
        path = root / f"{split}-{i}.npz"
        if path.exists():
            with np.load(path) as old:
                assert old["source"].item() == v["file"]
            continue
        if split == "train":
            xs = []
            ys = []
            for images, labels, t in windows(v, np.random.default_rng(411 + i)):
                idx = np.linspace(0, len(t) - 1, min(5, len(t)), dtype=int)
                xs.append(extract(images[idx]))
                ys.append(labels[idx])
            data = dict(x=np.concatenate(xs), y=np.concatenate(ys))
        else:
            times, images = stream(v)
            with np.load(OUT / f"val-mask-{i}.npz") as masks:
                assert masks["source"].item() == v["file"] and np.array_equal(times, masks["time"])
                good = masks["valid"] & (np.ptp(images, axis=(1, 2)) >= 8)
            data = dict(x=extract(clean(images.copy())), t=times, valid=good)
            del images
        with path.with_suffix(".part").open("wb") as h:
            np.savez(h, source=v["file"], **data)
        path.with_suffix(".part").replace(path)
        print(split, i, len(data["x"]), np.sum(data["x"][:, [5, 11]].any(1)), flush=True)
