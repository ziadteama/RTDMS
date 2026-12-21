#!/usr/bin/env python3
"""Texting v3: Drive&Act (inner-mirror NIR view) activity labels -> a <video>.json timeline next
to each video, so texting_build_dataset.py / texting_eval.py can read them.

    python scripts/texting_convert_driveact.py D:/RTDMS_DataSet/iccv_activities_3s \\
        D:/RTDMS_DataSet/inner_mirror --dry-run

Drive&Act: 15 drivers in an automated-driving car, NIR camera at the rear-view mirror (the
closest public view to ours). The mid-level CSVs are read by the same reader as the eating work
(rtdms_distraction.datasets.driveact), with the texting label list below:
interacting_with_phone -> texting (phone in hand, looking at it); sitting_still -> normal;
talking_on_phone -> phone_call; everything else in the list -> a hard negative (reading,
writing, laptop, display, eating, drinking, ...: something in the hands while looking down).
Car entry / exit, doors, seat belt, jacket and backpack are left out (no texting look-alike, and
often outside the seat). Driver split: configs/driveact_split.json (10 train / 2 val / 3 test),
printed as $dval / $dtest at the end.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from texting_common import print_split, segment_timelines, write_sidecars  # noqa: E402

from rtdms_distraction.datasets import driveact, norm  # noqa: E402

TEXTING_LABELS = {norm(k): v for k, v in {
    "interacting_with_phone": "texting",
    "sitting_still": "normal",
    "talking_on_phone": "phone_call",
    "reading_newspaper": "neg_reading",
    "reading_magazine": "neg_reading",
    "writing": "neg_writing",
    "working_on_laptop": "neg_laptop",
    "opening_laptop": "neg_laptop",
    "closing_laptop": "neg_laptop",
    "using_multimedia_display": "neg_display",
    "pressing_automation_button": "neg_display",
    "eating": "neg_eating",
    "drinking": "neg_drinking",
    "preparing_food": "neg_food",
    "opening_bottle": "neg_food",
    "closing_bottle": "neg_food",
    "fetching_an_object": "neg_reaching",
    "placing_an_object": "neg_reaching",
    "putting_on_sunglasses": "neg_hand_on_head",
    "taking_off_sunglasses": "neg_hand_on_head",
    "looking_or_moving_around": "neg_looking_around",
}.items()}


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("annotations", help="folder with the activities_3s mid-level CSVs")
    p.add_argument("videos", help="folder with the inner_mirror vpN/*.mp4 videos")
    p.add_argument("--view", default="inner_mirror")
    p.add_argument("--split", default=str(ROOT / "configs" / "driveact_split.json"))
    p.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    tls = segment_timelines(driveact(args.annotations, args.videos, view=args.view,
                                     labels=TEXTING_LABELS))
    written, kept, secs = write_sidecars(tls, "driveact", args.dry_run)
    drivers = sorted({d for d, _ in tls.values()}, key=lambda d: int(d.split("_")[-1])
                     if d.split("_")[-1].isdigit() else 0)
    print(f"{len(tls)} videos, {len(drivers)} drivers; "
          f"{'would write' if args.dry_run else 'wrote'} {written} sidecars"
          + (f", kept {kept} written by something else" if kept else ""))
    print("minutes per label:", {k: round(v / 60, 1) for k, v in
                                 sorted(secs.items(), key=lambda x: -x[1])})
    split = json.loads(Path(args.split).read_text(encoding="utf8"))
    print_split(drivers, split, {"val": "$dval", "test": "$dtest"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
