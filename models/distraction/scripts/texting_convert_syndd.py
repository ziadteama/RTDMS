#!/usr/bin/env python3
"""Texting v3: SynDD rear-view (mirror camera, IR) annotations -> a <video>.json timeline next
to each rear-view video, so texting_build_dataset.py / texting_eval.py can read them.

    python scripts/texting_convert_syndd.py D:/rtdms-data/public/syndd --dry-run
    python scripts/texting_convert_syndd.py D:/rtdms-data/public/syndd

SynDD (AI City 2024 track 3, A1; fetch with scripts/fetch_syndd.py) is the public data closest
to our camera: infrared, mounted at the rear-view mirror. The per-driver CSVs are read by the
same adapter as the other SynDD tools (rtdms_distraction.datasets.syndd, rear view only).
Labels: Text (Right) / Text (Left) -> texting; normal forward driving -> normal; phone call
right / left -> phone_call; drinking -> neg_drinking; eating -> neg_eating; the look-alikes
(reaching, control panel, pick up, talking, yawning, hand on head, singing) keep their neg_*
name. A sidecar written by something else (record.py) is never overwritten.

At the end it prints the driver split of configs/syndd_split.json as PowerShell lines
($sval / $stest) for --val-subjects / --skip-subjects / --only-subjects.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_distraction.datasets import syndd  # noqa: E402

sys.path.insert(0, str(Path(__file__).resolve().parent))
from texting_common import print_split, segment_timelines, write_sidecars  # noqa: E402

LABELS = {"phone_in_hand": "texting", "normal": "normal", "phone_right_ear": "phone_call",
          "phone_left_ear": "phone_call", "drinking": "neg_drinking", "eating": "neg_eating"}


def map_label(label: str) -> str:
    return LABELS.get(label, label if label.startswith("neg_") else f"neg_{label}")


def timelines(segments) -> dict[Path, tuple[str, list[dict]]]:
    """video -> (driver, timeline sorted by start)."""
    return segment_timelines(segments, map_label)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("root", help="SynDD folder (user_id_* folders with a CSV + Rearview videos)")
    p.add_argument("--split", default=str(ROOT / "configs" / "syndd_split.json"))
    p.add_argument("--dry-run", action="store_true", help="report only, write nothing")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    tls = timelines(syndd(args.root, view="rear"))
    if not tls:
        print(f"no rear-view videos with annotations under {args.root}")
        return 1
    written, kept, secs = write_sidecars(tls, "syndd", args.dry_run)
    drivers = sorted({d for d, _ in tls.values()})
    print(f"{len(tls)} rear-view videos, {len(drivers)} drivers; "
          f"{'would write' if args.dry_run else 'wrote'} {written} sidecars"
          + (f", kept {kept} written by something else" if kept else ""))
    print("minutes per label:", {k: round(v / 60, 1) for k, v in
                                 sorted(secs.items(), key=lambda x: -x[1])})
    split = json.loads(Path(args.split).read_text(encoding="utf8")) if Path(args.split).is_file() \
        else {}
    print_split(drivers, split, {"val": "$sval", "test": "$stest"})
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
