"""Build a driver-held-out split CSV for Drive&Act mirror train clips."""

import argparse
import csv
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.datasets.mirror_split import analyze_participant_ranges, holdout_split
from rtdms_eating.datasets.sources import _video_frame_count


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--clips-root", type=Path, required=True)
    parser.add_argument("--annotations-dir", type=Path, required=True)
    parser.add_argument("--held-out", type=int, nargs="+", required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()

    chunks = defaultdict(list)
    for split in ("train", "val"):
        path = args.annotations_dir / f"midlevel.chunks_90.split_0.{split}.csv"
        with path.open(newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                chunks[row["activity"]].append(row)

    files = {}
    for folder in sorted((args.clips_root / "train").iterdir()):
        if not folder.is_dir():
            continue
        for video in sorted(folder.iterdir()):
            match = re.fullmatch(r"inner_mirror([0-9]+)\.(?i:mp4)", video.name)
            if match and video.is_file():
                key = (folder.name, int(match[1]))
                if key in files:
                    parser.error(f"Duplicate clip index: {video}")
                files[key] = video

    clips = [
        (activity, index, _video_frame_count(files[activity, index]))
        for activity, index in sorted(files)
    ]
    possible, discarded = analyze_participant_ranges(clips, chunks)
    for activity, count in discarded.items():
        print(f"{activity}: discarded anchors {count}")
    if missing := [activity for activity in discarded if not chunks.get(activity)]:
        parser.error(f"Missing chunk rows for {', '.join(missing)}")
    splits = holdout_split(possible, set(args.held_out))

    counts = Counter()
    args.out.parent.mkdir(parents=True, exist_ok=True)
    with args.out.open("w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(("activity", "file", "frames", "possible", "split"))
        for activity, index, frames in clips:
            key = (activity, index)
            split = splits[key]
            participants = ";".join(map(str, sorted(possible[key])))
            writer.writerow((activity, files[key].name, frames, participants, split))
            label = activity if activity in ("eating", "drinking") else "other"
            counts[split, label] += 1
    for split in ("train", "val", "drop"):
        print(
            split, *(f"{label}={counts[split, label]}" for label in ("eating", "drinking", "other"))
        )


if __name__ == "__main__":
    main()
