#!/usr/bin/env python3
"""DMD (Vicomtech Driver Monitoring Dataset) distraction annotations -> texting v3 timelines.

    python scripts/texting_convert_dmd.py D:/datasets/dmd --dry-run   # what it would do
    python scripts/texting_convert_dmd.py D:/datasets/dmd             # write the timelines

For each distraction annotation file (VCD JSON, default glob *ann*distraction*.json) it finds
the matching camera video in the same folder (default: the RGB body camera, the view closest to
the RTDMS mirror camera), reads the driver_actions intervals and writes <video>.json next to it:
{"subject", "source": "dmd", "measured_fps", "timeline": [{start, end, label}]}, the format
record.py writes, so texting_build_dataset.py / texting_eval.py read DMD clips like own ones.

Labels: texting_right / texting_left stay (positives); safe_drive -> normal; phonecall_* ->
phone_call; every other action -> neg_<action>; unclassified / NAN / "--" are left out.

Checked against the public DMD docs (2026): the action names come from the annotation tool's
config. NOT checked against a real file: the exact JSON key path (handled loosely: openlabel /
vcd / top level, "actions", "type", "frame_intervals" with "frame_start" / "frame_end"), the
file names, and whether the annotation frame numbers (made on the 3-camera mosaic) line up with
the body video. Run --dry-run first, then open one body video at a texting interval's start
time and check the driver is texting; if the labels are early / late, pass --offset FRAMES.

Licence: CC BY-NC-ND 4.0, and only some subjects are unrestricted (DMD README); by default only
those are written (--all-subjects to include the rest). Keep crops and models made from DMD
inside the project; do not redistribute them.
"""

from __future__ import annotations

import argparse
import json
import re
from pathlib import Path

import cv2

UNRESTRICTED = {1, 5, 6, 7, 9, 10, 13, 14, 23, 28, 29, 33, 36, 37}  # DMD README, 2026
# driver_actions level of the DMD annotation tool (config_distraction.json)
DRIVER_ACTIONS = {"safe_drive", "texting_right", "phonecall_right", "texting_left",
                  "phonecall_left", "radio", "drinking", "reach_side", "hair_and_makeup",
                  "talking_to_passenger", "reach_backseat", "change_gear",
                  "standstill_or_waiting", "unclassified"}
SKIP = {"unclassified", "nan", "--", ""}


def map_label(action_type: str) -> str | None:
    a = action_type.split("/")[-1].strip().lower()
    if a in SKIP:
        return None
    if a.startswith("texting"):
        return a
    if a == "safe_drive":
        return "normal"
    if a.startswith("phonecall") or a.startswith("phone_call"):
        return "phone_call"
    return f"neg_{a}"


def read_actions(ann: dict) -> list[tuple[int, int, str]]:
    """(frame_start, frame_end inclusive, raw type) for every driver action interval."""
    root = ann.get("openlabel") or ann.get("vcd") or ann
    out = []
    for act in (root.get("actions") or {}).values():
        typ = str(act.get("type") or act.get("name") or "")
        level, _, name = typ.rpartition("/")
        # other levels (gaze_on_road, hands_using_wheel, talking, ...) are not driver actions
        if level and level != "driver_actions":
            continue
        if not level and name.lower() not in DRIVER_ACTIONS:
            continue
        for iv in act.get("frame_intervals") or []:
            out.append((int(iv["frame_start"]), int(iv["frame_end"]), typ))
    return sorted(out)


def to_timeline(actions, fps: float, offset: int) -> list[dict]:
    """Frame intervals -> merged second intervals with RTDMS labels."""
    segs: list[list] = []
    for a, b, typ in actions:
        lab = map_label(typ)
        if lab is None:
            continue
        start, end = (a + offset) / fps, (b + 1 + offset) / fps
        if end <= 0:
            continue
        start = max(0.0, start)
        if segs and segs[-1][2] == lab and start - segs[-1][1] <= 1.0 / fps + 1e-6:
            segs[-1][1] = max(segs[-1][1], end)
        else:
            segs.append([start, end, lab])
    return [{"start": round(a, 3), "end": round(b, 3), "label": lab} for a, b, lab in segs]


def subject_id(path: Path, rx: re.Pattern) -> int | None:
    m = rx.search(path.as_posix())
    return int(m.group(1)) if m else None


def find_video(ann_path: Path, stream: str, camera: str) -> Path | None:
    cands = [p for p in ann_path.parent.glob("*.mp4")
             if stream in p.stem.lower() and camera in p.stem.lower()]
    if not cands:
        return None

    def common(p: Path) -> int:
        n = 0
        for x, y in zip(p.stem, ann_path.stem, strict=False):
            if x != y:
                break
            n += 1
        return n

    return max(cands, key=common)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("root", help="DMD folder (searched recursively)")
    p.add_argument("--ann-glob", default="*ann*distraction*.json")
    p.add_argument("--stream", default="rgb", help="video stream in the file name (rgb / ir)")
    p.add_argument("--camera", default="body", help="camera in the file name (body / face / hands)")
    p.add_argument("--offset", type=int, default=0, help="frames added to every annotation")
    p.add_argument("--subject-regex", default=r"/(\d+)/s\d+/",
                   help="group 1 = subject id, matched on the annotation path "
                        "(DMD folders: <group>/<subject id>/<session>/)")
    p.add_argument("--all-subjects", action="store_true",
                   help="also restricted subjects (check the DMD licence first)")
    p.add_argument("--dry-run", action="store_true")
    return p.parse_args(argv)


def main(argv=None) -> int:
    args = parse_args(argv)
    rx = re.compile(args.subject_regex)
    anns = sorted(Path(args.root).rglob(args.ann_glob))
    if not anns:
        print(f"no annotation files matching {args.ann_glob} under {args.root}")
        return 1
    written, totals = 0, {}
    for ann_path in anns:
        sid = subject_id(ann_path, rx)
        if sid is None:
            print(f"skip {ann_path.name}: no subject id (fix --subject-regex)")
            continue
        if sid not in UNRESTRICTED and not args.all_subjects:
            continue
        video = find_video(ann_path, args.stream, args.camera)
        if video is None:
            print(f"skip {ann_path.name}: no *{args.stream}*{args.camera}*.mp4 next to it")
            continue
        cap = cv2.VideoCapture(str(video))
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        cap.release()
        if fps <= 0:
            print(f"skip {video.name}: cannot read its frame rate")
            continue
        acts = read_actions(json.loads(ann_path.read_text(encoding="utf8")))
        tl = to_timeline(acts, fps, args.offset)
        if not tl:
            print(f"skip {ann_path.name}: no driver_actions found (check the JSON layout)")
            continue
        for s in tl:
            totals[s["label"]] = totals.get(s["label"], 0.0) + s["end"] - s["start"]
        side = video.with_suffix(".json")
        if side.is_file() and json.loads(side.read_text(encoding="utf8")).get("source") != "dmd":
            print(f"skip {video.name}: {side.name} exists and was not written by this script")
            continue
        meta = {"subject": f"dmd_{sid}", "source": "dmd", "measured_fps": fps,
                "annotation": ann_path.name, "offset_frames": args.offset, "timeline": tl}
        n_tx = sum(s["label"].startswith("texting") for s in tl)
        print(f"{'would write' if args.dry_run else 'wrote'} {side.name}: dmd_{sid}, {fps:g} fps, "
              f"{len(tl)} segments ({n_tx} texting)")
        if not args.dry_run:
            side.write_text(json.dumps(meta, indent=1), encoding="utf8")
        written += 1
    print(f"{written} videos; seconds per label:",
          {k: round(v) for k, v in sorted(totals.items(), key=lambda x: -x[1])})
    return 0 if written else 1


if __name__ == "__main__":
    raise SystemExit(main())
