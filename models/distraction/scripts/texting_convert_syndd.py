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
from collections import Counter, defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_distraction.datasets import syndd  # noqa: E402

LABELS = {"phone_in_hand": "texting", "normal": "normal", "phone_right_ear": "phone_call",
          "phone_left_ear": "phone_call", "drinking": "neg_drinking", "eating": "neg_eating"}


def map_label(label: str) -> str:
    return LABELS.get(label, label if label.startswith("neg_") else f"neg_{label}")


def timelines(segments) -> dict[Path, tuple[str, list[dict]]]:
    """video -> (driver, timeline sorted by start)."""
    out: dict[Path, tuple[str, list[dict]]] = {}
    by = defaultdict(list)
    drivers = {}
    for s in segments:
        if s.end_s > s.start_s:
            by[s.video].append(dict(start=round(s.start_s, 2), end=round(s.end_s, 2),
                                    label=map_label(s.label)))
            drivers[s.video] = s.driver
    for v, tl in by.items():
        out[v] = (drivers[v], sorted(tl, key=lambda x: x["start"]))
    return out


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
    secs: Counter = Counter()
    written = kept = 0
    for video, (driver, tl) in sorted(tls.items()):
        for seg in tl:
            secs[seg["label"]] += seg["end"] - seg["start"]
        side = video.with_suffix(".json")
        if side.is_file():
            old = json.loads(side.read_text(encoding="utf8"))
            if old.get("source") not in (None, "syndd"):
                kept += 1
                continue
        if not args.dry_run:
            side.write_text(json.dumps(dict(subject=driver, source="syndd", timeline=tl),
                                       indent=1), encoding="utf8")
        written += 1
    drivers = sorted({d for d, _ in tls.values()})
    print(f"{len(tls)} rear-view videos, {len(drivers)} drivers; "
          f"{'would write' if args.dry_run else 'wrote'} {written} sidecars"
          + (f", kept {kept} written by something else" if kept else ""))
    print("minutes per label:", {k: round(v / 60, 1) for k, v in secs.most_common()})
    split = json.loads(Path(args.split).read_text(encoding="utf8")) if Path(args.split).is_file() \
        else {}
    for name, var in (("val", "$sval"), ("test", "$stest")):
        subs = [d for d in drivers if split.get(d) == name]
        print(f'{var} = "{",".join(subs)}"')
    missing = [d for d in drivers if d not in split]
    if missing:
        print("not in the split file (go to train):", missing)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
