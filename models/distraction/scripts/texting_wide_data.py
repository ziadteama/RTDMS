"""Wide rear-mirror views from original public A1 media. No persistent image cache."""

import json
import re
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from texting_raw import targets

# Crop excludes the passenger. Mask the date/time so the classifier cannot read activity order.
CROP = "crop=1408:1056:512:0,scale=256:192:flags=area,format=gray"
SOURCE = Path("D:/rtdms-data/public/syndd/A1")
BASE = Path("D:/rtdms-data/texting-ir-clean")
OUT = BASE / "syndd-wide"


def clean(x):
    x[..., 177:192, 100:240] = 112
    return x


def records(split, allow_test=False):
    if split not in {"train", "val"} and not (allow_test and split == "test"):
        raise ValueError("test locked")
    data = json.loads((BASE / "syndd/manifest.json").read_text())["videos"]
    drivers = {}
    for v in data.values():
        if v["split"] == "quarantine":
            continue
        if drivers.setdefault(v["driver"], v["split"]) != v["split"]:
            raise ValueError("driver overlap")
    return [v for v in data.values() if v["split"] == split]


def decode(video):
    source = SOURCE / video["file"]
    if source.stat().st_size != video["bytes"]:
        raise ValueError("original size changed")
    cmd = [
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
    p = subprocess.run(cmd, capture_output=True, check=True)
    times = np.array([float(s) for s in re.findall(rb"pts_time:([\d.]+)", p.stderr)])
    images = np.frombuffer(p.stdout, np.uint8).reshape(-1, 192, 256)
    if len(times) != len(images) or not len(times) or np.any(np.diff(times) <= 0):
        raise ValueError("bad frame timestamps")
    events = video["events"]
    assignment = targets(events, times)
    a, b, c = np.array(events)[assignment.clip(min=0)].T
    # Outlier long intervals that include other actions are not reliable training labels.
    keep = (assignment >= 0) & (times >= a + 0.5) & (times < b - 0.5) & (b - a <= 35)
    return clean(images[keep]), c[keep], times[keep]


def group(labels):
    # Explicit side tasks, separate calls, eating/drinking, controls, reaching, and other.
    return np.array([0, 4, 3, 3, 4, 1, 2, 6, 5, 6, 6, 7, 7, 7, 7, 7])[labels]


def load(split):
    videos = records(split)
    images, labels = [], []
    with ThreadPoolExecutor(4) as pool:
        for i, (x, y, _) in enumerate(pool.map(decode, videos), 1):
            images.append(x)
            labels.append(y)
            if i % 10 == 0 or i == len(videos):
                print(split, i, "/", len(videos), sum(map(len, labels)), flush=True)
    return np.concatenate(images), group(np.concatenate(labels))


def external():
    root = BASE / "extra/3mdad-ir2"
    paths = json.loads((root / "sources.json").read_text())
    images, labels = [], []
    for file in paths:
        action = int(file.split("/")[3][2:])
        img = cv2.imread(str(root / Path(file).name), cv2.IMREAD_UNCHANGED)
        if img is None or img.ndim != 2:
            raise ValueError("bad external input")
        # The front Kinect looks from the opposite side relative to the SynDD mirror.
        # Only score binary interaction, never infer handedness from a flipped view.
        im = cv2.medianBlur((img >> 8).astype(np.uint8), 3)
        images.append(cv2.resize(im[:, ::-1], (256, 192), interpolation=cv2.INTER_AREA))
        labels.append(action in (5, 6))
    return clean(np.stack(images)), np.array(labels)
