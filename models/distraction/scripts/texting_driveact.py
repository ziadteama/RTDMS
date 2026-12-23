"""Index the original Drive&Act center mirror, preserving gaps and subject boundaries."""

import argparse
import csv
import io
import json
import zipfile
from collections import Counter
from pathlib import Path


def index(activities, files):
    people = {}
    videos = {}
    for split in ("train", "val", "test"):
        member = f"activities_3s/inner_mirror/midlevel.chunks_90.split_0.{split}.csv"
        with activities.open(member) as raw:
            for row in csv.DictReader(io.TextIOWrapper(raw, encoding="utf-8-sig")):
                person = row["participant_id"]
                name = row["file_id"]
                if people.setdefault(person, split) != split or not name.startswith(f"vp{person}/"):
                    raise ValueError("inconsistent participant or split")
                file = f"inner_mirror/{name}.mp4"
                if file not in files:
                    raise ValueError(f"missing {file}")
                video = videos.setdefault(file, dict(driver=person, split=split, events={}))
                group = video["events"].setdefault(
                    row["annotation_id"], dict(activity=row["activity"], spans=[])
                )
                a, b = int(row["frame_start"]), int(row["frame_end"])
                if group["activity"] != row["activity"] or not 0 <= a < b:
                    raise ValueError("ambiguous annotation")
                group["spans"].append([a, b])
    for video in videos.values():
        for event in video["events"].values():
            merged = []
            for a, b in sorted(event["spans"]):
                if merged and a <= merged[-1][1]:
                    merged[-1][1] = max(merged[-1][1], b)
                else:
                    merged.append([a, b])
            event["spans"] = merged
    return videos


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--directory-only", type=Path, help="ZIP central directory for early audit")
    args = parser.parse_args()
    with (
        zipfile.ZipFile(args.folder / "activities.zip") as labels,
        zipfile.ZipFile(args.directory_only or args.folder / "inner_mirror.zip") as video,
    ):
        data = index(labels, set(video.namelist()))
        if args.directory_only is None:
            if video.testzip() is not None:
                raise ValueError("archive CRC failed")
            (args.folder / "index.json").write_text(json.dumps(data, indent=2))
        else:
            print("Provisional directory match only. Media not verified.")
    for split in ("train", "val", "test"):
        rows = [v for v in data.values() if v["split"] == split]
        counts = Counter(e["activity"] for v in rows for e in v["events"].values())
        print(
            split,
            len(rows),
            "videos",
            counts["interacting_with_phone"],
            "interactions",
            counts["talking_on_phone"],
            "calls",
        )


if __name__ == "__main__":
    main()
