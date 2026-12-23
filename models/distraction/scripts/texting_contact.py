"""Training-only phone-centered hand coverage diagnostic. No saved crops or landmarks."""

import argparse
from pathlib import Path

import cv2
import numpy as np
from texting_grip import PHONE
from texting_phone_trainset import cache_ok, decode
from texting_wide_data import OUT, records

ROOT = OUT / "contact-v1"


def region(box):
    b = np.asarray(box, dtype=float)
    if b.shape != (4,) or not ((b >= 0) & (b <= 1)).all():
        return None
    lo, hi = b.reshape(2, 2) * [640, 480]
    if np.min(hi - lo) < 3:
        return None
    side = int(np.clip(4 * max(hi - lo), 160, 480))
    origin = np.clip(((lo + hi - side) / 2).round(), 0, [640 - side, 480 - side]).astype(int)
    return origin, side, (np.array([lo, hi]) - origin) / side


def contact(hands, bounds):
    """Two distinct distal finger chains near the box. Missing hand is unknown."""
    seen = False
    for hand in hands:
        points = np.asarray(hand)
        if points.shape != (21, 2) or not np.isfinite(points).all():
            continue
        seen = True
        lo, hi = bounds
        pad = 0.1 * max(hi - lo)
        tips = points[1:].reshape(5, 4, 2)[:, 2:]
        near = ((tips >= lo - pad) & (tips <= hi + pad)).all(2)
        if near.any(1).sum() >= 2:
            return 1
    return 0 if seen else -1


def run(model, stride):
    import mediapipe as mp

    vision = mp.tasks.vision
    opts = vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        num_hands=2,
        min_hand_detection_confidence=0.35,
        min_hand_presence_confidence=0.35,
    )
    ROOT.mkdir(exist_ok=True)
    with vision.HandLandmarker.create_from_options(opts) as net:
        for i, v in enumerate(records("train")):
            dest = ROOT / f"v{i}.npz"
            if i % stride or dest.exists():
                continue
            cache = OUT / f"phone-train/v{i}.npz"
            if not cache_ok(cache, v, PHONE):
                raise ValueError("wrong phone source")
            t, y, x = decode(v)
            with np.load(cache) as z:
                if not np.array_equal(t, z["t"]) or not np.array_equal(y, z["label"]):
                    raise ValueError("alignment")
                p, box = z["phone"], z["box"]
            status = np.full(len(t), -2, np.int8)
            for k in np.flatnonzero(p >= 0.15):
                roi = region(box[k])
                if roi is None:
                    status[k] = -1
                    continue
                (a, b), side, bounds = roi
                rgb = cv2.cvtColor(x[k, b : b + side, a : a + side], cv2.COLOR_GRAY2RGB)
                pred = net.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
                status[k] = contact(
                    [[(q.x, q.y) for q in hand] for hand in pred.hand_landmarks], bounds
                )
            with dest.with_suffix(".part").open("wb") as f:
                np.savez(f, source=v["file"], t=t, y=y, p=p, status=status)
            dest.with_suffix(".part").replace(dest)
            print(i, len(t), sum(status >= -1), sum(status >= 0), sum(status == 1), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("model", type=Path)
    parser.add_argument("--stride", type=int, default=1)
    args = parser.parse_args()
    run(args.model, args.stride)
