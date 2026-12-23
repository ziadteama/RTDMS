"""Train-only YOLO phone scores on ~1 Hz keyframes. Persist scores, boxes, labels."""

import argparse
import re
import subprocess
from pathlib import Path

import cv2
import numpy as np
from texting_phone_replay import CROP, HEIGHT, WIDTH, best, clean, load_model, sha256
from texting_raw import targets
from texting_wide_data import OUT, SOURCE, records

CONF = 0.01
CLASS_ID = 67
FOLDER = "phone-train"


def ffmpeg_cmd(source):
    return [
        "ffmpeg",
        "-nostdin",
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-threads",
        "3",
        "-skip_frame",
        "nokey",
        "-i",
        str(source),
        "-filter_threads",
        "1",
        "-vf",
        CROP + ",showinfo",
        "-fps_mode",
        "passthrough",
        "-an",
        "-f",
        "rawvideo",
        "pipe:1",
    ]


def decode(video):
    """Fresh original MP4 -> (t, labels, frames) at 640x480 grey. RAM only."""
    source = SOURCE / video["file"]
    if source.stat().st_size != video["bytes"]:
        raise ValueError("original size changed")
    proc = subprocess.run(ffmpeg_cmd(source), capture_output=True, check=True)
    times = np.array([float(s) for s in re.findall(rb"pts_time:([\d.]+)", proc.stderr)])
    frames = np.frombuffer(proc.stdout, np.uint8).reshape(-1, HEIGHT, WIDTH)
    if len(times) != len(frames) or not len(times) or np.any(np.diff(times) <= 0):
        raise ValueError("bad frame timestamps")
    times, frames = times[::2], np.array(frames[::2], copy=True)
    events = video["events"]
    assignment = targets(events, times)
    a, b, c = np.array(events)[assignment.clip(min=0)].T
    keep = (assignment >= 0) & (times >= a + 0.5) & (times < b - 0.5) & (b - a <= 35)
    return times[keep], c[keep].astype(np.int16), clean(frames[keep])


def predict_batch(model, frames):
    images = [cv2.cvtColor(frame, cv2.COLOR_GRAY2BGR) for frame in frames]
    results = model.predict(
        images,
        conf=CONF,
        classes=[CLASS_ID],
        save=False,
        verbose=False,
        device=0,
        half=True,
    )
    phone = np.zeros(len(frames), np.float32)
    box = np.zeros((len(frames), 4), np.float32)
    for i, result in enumerate(results):
        phone[i], box[i] = best(result)
    return phone, box


def cache_ok(path, video, digest):
    if not path.exists():
        return False
    with np.load(path) as saved:
        return saved["source"].item() == video["file"] and str(saved["hash"].item()) == digest


def save_atomic(path, source, t, label, phone, box, digest):
    path = Path(path)
    part = path.with_suffix(".part")
    with part.open("wb") as handle:
        np.savez(
            handle,
            t=np.asarray(t, float),
            label=np.asarray(label),
            phone=np.asarray(phone, np.float32),
            box=np.asarray(box, np.float32),
            source=source,
            hash=digest,
        )
    part.replace(path)


def run(weights, batch=16, limit=None, root=None):
    root = OUT if root is None else Path(root)
    videos = records("train")
    if limit is not None:
        videos = videos[: int(limit)]
    digest = sha256(weights)
    folder = root / FOLDER
    folder.mkdir(parents=True, exist_ok=True)
    model = None
    total = len(videos)
    batch = max(1, int(batch))
    for i, video in enumerate(videos):
        path = folder / f"v{i}.npz"
        if cache_ok(path, video, digest):
            print("train", i + 1, "/", total, "resume", flush=True)
            continue
        t, labels, frames = decode(video)
        if model is None:
            model = load_model(weights)
        phones, boxes = [], []
        n_batch = (len(frames) + batch - 1) // batch if len(frames) else 0
        for b, start in enumerate(range(0, len(frames), batch), 1):
            phone, box = predict_batch(model, frames[start : start + batch])
            phones.append(phone)
            boxes.append(box)
            print("train", i + 1, "/", total, "batch", b, "/", n_batch, flush=True)
        phone = np.concatenate(phones) if phones else np.zeros(0, np.float32)
        box = np.concatenate(boxes) if boxes else np.zeros((0, 4), np.float32)
        save_atomic(path, video["file"], t, labels, phone, box, digest)
        print("train", i + 1, "/", total, len(t), flush=True)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--limit", type=int)
    parser.add_argument("--batch", type=int, default=16)
    args = parser.parse_args(argv)
    run(args.weights, args.batch, args.limit)


if __name__ == "__main__":
    main()
