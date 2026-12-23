"""Single-driver offline phone/wrist proximity diagnostic. No grip ground truth."""

import argparse

import numpy as np
from texting_arm_features import ArmFeatures
from texting_phone_replay import cache_hit, settings_blob, sha256
from texting_wide_data import OUT, clean, records
from texting_wide_masks import stream

ROOT = OUT / "grip-v1"
PHONE = "85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5"
POSE = "df718ddc6b76a75b7b25994156d0d53ea539f63434a6dffe39b48355a0079141"


def distance(points, box):
    """Minimum wrist-to-box gap in shoulder widths. NaN means unobserved."""
    if points is None or points.shape != (17, 3) or not np.isfinite(points).all():
        return np.nan
    xy = points[:, :2]
    good = (points[:, 2] >= 0.5) & (points[:, 2] <= 1) & (xy > 1).all(1) & (xy < [254, 190]).all(1)
    width = np.linalg.norm(xy[5] - xy[6])
    wrists = xy[9:11][good[9:11]]
    if not good[5:7].all() or width < 12 or not len(wrists):
        return np.nan
    bounds = np.asarray(box).reshape(2, 2)
    if not ((bounds >= 0) & (bounds <= 1)).all() or not (bounds[1] > bounds[0]).all():
        return np.nan
    lo, hi = bounds * [256, 192]
    return np.linalg.norm(wrists - np.clip(wrists, lo, hi), axis=1).min() / width


def collect(start, step):
    ROOT.mkdir(exist_ok=True)
    model = OUT / "pose-probe/yolo26n-pose.onnx"
    if sha256(model) != POSE:
        raise ValueError("pose drift")
    net = ArmFeatures(model)
    for i, v in enumerate(records("val")):
        file = ROOT / f"val-{i}.npz"
        if i < start or (i - start) % step or file.exists():
            continue
        path = OUT / f"phone-v1/val-{i}.npz"
        t, images = stream(v)
        if not cache_hit(path, v, t, PHONE, settings_blob(67, 640, 16, "phone-v1")):
            raise ValueError("missing phone cache")
        with np.load(path) as z, np.load(OUT / f"val-mask-{i}.npz") as mask:
            if mask["source"].item() != v["file"] or not np.array_equal(mask["time"], t):
                raise ValueError("mask drift")
            valid = mask["valid"].astype(bool) & (np.ptp(images, axis=(1, 2)) >= 8)
            p, boxes = z["phone"], z["box"]
        if not ((p >= 0) & (p <= 1)).all():
            raise ValueError("phone score")
        gap = np.full(len(t), np.nan, np.float32)
        images = clean(images.copy())
        for k in np.flatnonzero(valid & (p >= 0.15)):
            gap[k] = distance(net.keypoints(images[k]), boxes[k])
        del images
        with file.with_suffix(".part").open("wb") as f:
            np.savez(f, t=t, valid=valid, p=p, gap=gap, source=v["file"])
        file.with_suffix(".part").replace(file)
        print(i, len(t), np.isfinite(gap).sum(), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--start", type=int, default=0)
    parser.add_argument("--step", type=int, default=1)
    args = parser.parse_args()
    collect(args.start, args.step)
