"""Fresh SynDD A1 mirror-only pilot. No legacy caches, weights or split inputs."""

import argparse
import csv
import hashlib
import json
import re
import subprocess
from collections import Counter
from pathlib import Path

import numpy as np

from rtdms_distraction.datasets import SYNDD_CLASSES, norm

# Conservative lower-cabin strip for a first coverage check, not final model geometry.
FILTER = "fps=2,crop=iw*0.60:ih*0.30:iw*0.40:ih*0.70,scale=256:72:flags=area,format=gray"


def seconds(value):
    h, m, s = map(int, value.strip().split(":"))
    if h < 0 or not (0 <= m < 60 and 0 <= s < 60):
        raise ValueError(value)
    return h * 3600 + m * 60 + s


def key(name):
    return norm(Path(name.strip()).stem).replace("noaudio", "")


def manifest(root):
    excluded = Counter()
    videos = {}
    for path in sorted(root.rglob("*")):
        if path.suffix.lower() != ".mp4" or not key(path.name).startswith("rearview"):
            continue
        driver = norm(path.parent.name)
        if not re.fullmatch(r"userid\d+", driver) or driver not in key(path.name):
            raise ValueError(f"Unexpected folder for {path}")
        if key(path.name) in videos:
            raise ValueError("duplicate video")
        videos[key(path.name)] = dict(
            file=path.relative_to(root).as_posix(),
            driver=driver,
            bytes=path.stat().st_size,
            events=[],
        )
    if not videos:
        raise ValueError("no mirror videos")
    for f in sorted(root.rglob("*.csv")):
        with f.open(encoding="utf-8-sig", newline="") as stream:
            for row in csv.DictReader(stream):
                if norm(row["Camera View"]) != "rearview":
                    continue
                v = videos.get(key(row["Filename"]))
                if not v or v["driver"] != norm(f.parent.name):
                    excluded["unmatched_or_ambiguous"] += 1
                    continue
                try:
                    start, end = seconds(row["Start Time"]), seconds(row["End Time"])
                    label = int(row["Label (Primary)"].strip().removeprefix("Class "))
                    if end <= start or label not in SYNDD_CLASSES:
                        raise ValueError
                except ValueError:
                    excluded["invalid_interval_or_label"] += 1
                    continue
                v["events"].append([start, end, label])
    people = sorted(
        {v["driver"] for v in videos.values() if v["events"]},
        key=lambda p: hashlib.sha256(("mirror-clean-v1/" + p).encode()).digest(),
    )
    for v in videos.values():
        v["events"].sort()
        if not v["events"]:
            v["split"] = "quarantine"
            continue
        rank = people.index(v["driver"])
        v["split"] = (
            "train"
            if rank < round(0.7 * len(people))
            else ("val" if rank < round(0.85 * len(people)) else "test")
        )
    return dict(filter=FILTER, excluded=dict(excluded), videos=videos)


def targets(events, times):
    labels = np.full(times.shape, -1, dtype=np.int16)
    for i, (a, b, _c) in enumerate(events):
        inside = (times >= a) & (times < b)
        labels[inside] = np.where(labels[inside] == -1, i, -2)
    return labels


def extract(root, out, name, v, device):
    dest = out / v["split"] / (name + ".npz")
    dest.parent.mkdir(exist_ok=True)
    fingerprint = hashlib.sha256(json.dumps([v, FILTER], sort_keys=True).encode()).hexdigest()
    if dest.exists():
        with np.load(dest) as old:
            if old["fingerprint"].item() != fingerprint:
                raise ValueError("stale shard")
        return
    video = root / v["file"]
    cmd = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-hwaccel",
        device,
        "-i",
        str(video),
        "-an",
        "-vf",
        FILTER,
        "-pix_fmt",
        "gray",
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    raw = subprocess.run(cmd, stdout=subprocess.PIPE, check=True).stdout
    frames = np.frombuffer(raw, np.uint8).reshape(-1, 72, 256)
    times = (np.arange(len(frames)) + 0.5) / 2
    if not len(frames):
        raise ValueError("empty video")
    event = targets(v["events"], times)
    keep = event >= 0
    with dest.with_suffix(".part").open("wb") as f:
        np.savez(
            f,
            gray=frames[keep],
            t=times[keep],
            event=event[keep],
            fingerprint=fingerprint,
            decoded=len(times),
            conflicts=int((event == -2).sum()),
        )
    dest.with_suffix(".part").replace(dest)
    print(name, len(times), int(keep.sum()), flush=True)


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("out", type=Path)
    p.add_argument("--split", choices=["train", "val"])
    p.add_argument("--limit", type=int)
    p.add_argument("--device", choices=["cuda", "none"], default="none")
    args = p.parse_args()
    if args.out.resolve().is_relative_to(args.root.resolve()):
        p.error("use a separate output directory")
    data = manifest(args.root)
    args.out.mkdir(parents=True, exist_ok=True)
    target = args.out / "manifest.json"
    payload = json.dumps(data, sort_keys=True, indent=2)
    if target.exists() and target.read_text() != payload:
        raise ValueError("manifest drift, choose a fresh directory")
    if not target.exists():
        target.write_text(payload)
    print(data["excluded"], flush=True)
    for split in ("train", "val", "test", "quarantine"):
        group = [v for v in data["videos"].values() if v["split"] == split]
        print(
            split,
            len({v["driver"] for v in group}),
            len(group),
            Counter(e[2] for v in group for e in v["events"]),
            flush=True,
        )
    jobs = [(name, v) for name, v in data["videos"].items() if v["split"] == args.split]
    for name, v in jobs[: args.limit]:
        extract(args.root, args.out, name, v, args.device)


if __name__ == "__main__":
    main()
