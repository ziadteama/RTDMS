#!/usr/bin/env python3
"""Texting v3, step 1: labelled recordings or images -> hand-crop dataset (phone / no_phone).

Build one folder per data source, then train on all of them (texting_train.py takes several):

    # own recordings (record.py --guided texting), split by subject
    python scripts/texting_build_dataset.py data/recordings --val-subjects P04,P09 \\
        --out data/texting_hands/own
    # DMD after texting_convert_dmd.py (videos with a .json timeline next to them)
    python scripts/texting_build_dataset.py D:/datasets/dmd --val-subjects dmd_33,dmd_36 \\
        --out data/texting_hands/dmd
    # a class-folder image dataset: say which folder names mean what
    python scripts/texting_build_dataset.py --images D:/datasets/mendeley/train \\
        --map c0=normal,c1=texting_right,c3=texting_left,c2=phone_call --source mendeley \\
        --out data/texting_hands/mendeley

Runs the live face mesh + YOLO26n-pose, keeps the hands inside the texting zone and saves each
hand as the exact crop the Pi classifies (texting.hand_crop). Label of a crop, from the clip /
image label:

- texting* / phone_hold*: one hand in the zone -> phone; two hands close together (on the same
  phone, < --pair-dist face heights apart) -> both phone; two hands apart: a label that names
  the hand (texting_right / texting_left = the driver's own right / left) -> that hand (pose
  wrist side) is phone and the other is left out; otherwise -> review/ (one may be on the
  wheel: sort by hand into phone/ or no_phone/, or leave out);
- any other label -> no_phone. Plain "normal" negatives are cut to --neg-ratio x the positives;
  the hard negatives (neg_*, phone_call, ...) are all kept.

Split is BY SUBJECT (never by frame). Images: the subject comes from --subject-regex (group 1
of a match on the path); without it every image goes to train, so the val numbers come from
sources with known drivers. Output: <out>/{train,val}/{phone,no_phone}/*.png, <out>/review/,
<out>/manifest.csv (with a source column). Look at a sample of each folder before training:
weak labels are the usual reason a model fails.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
import re
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from texting_common import (  # noqa: E402
    ImageFaces,
    add_view_args,
    face_center,
    find_images,
    find_videos,
    frames,
    has_phone,
    label_at,
    load_timeline,
    source_of,
    subject_of,
)

from rtdms_distraction.config import load_pipeline_config  # noqa: E402
from rtdms_distraction.texting import (  # noqa: E402
    ARMS,
    FaceFrame,
    PoseSampler,
    TextingConfig,
    hand_crop,
    hand_points,
    in_texting_zone,
    load_texting_config,
    ncnn_pose_estimator,
)

FIELDS = ["file", "split", "cls", "label", "source", "subject", "video", "t", "hand"]


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("inputs", nargs="*", help="recording folders or video files")
    p.add_argument("--images", help="root of a class-folder image dataset (needs --map)")
    p.add_argument("--map", help="image folder name=label, comma-separated, e.g. "
                                 "c0=normal,c1=texting_right; unmapped folders are skipped")
    p.add_argument("--source", help="dataset name for the manifest (default: from the clip's "
                                    ".json, else 'own'; images: required)")
    p.add_argument("--subject-regex", help="images: regex whose group 1 is the driver id")
    p.add_argument("--max-per-folder", type=int,
                   help="images: at most this many per folder, evenly spaced (consecutive "
                        "frames are near duplicates; saves hours on large sets)")
    p.add_argument("--out", default="data/texting_hands/own")
    p.add_argument("--val-subjects", help="comma-separated subjects for val")
    p.add_argument("--val-frac", type=float, default=0.2,
                   help="without --val-subjects: this share of subjects (by name hash) is val")
    p.add_argument("--skip-subjects", help="comma-separated subjects left out entirely "
                                           "(e.g. a dataset's test drivers)")
    p.add_argument("--only-subjects", help="comma-separated: build only these subjects")
    p.add_argument("--trim", type=float, default=1.0, help="skip s at each segment edge")
    p.add_argument("--every", type=float, help="seconds between samples (default pose_dt)")
    p.add_argument("--pair-dist", type=float, default=0.8)
    p.add_argument("--neg-ratio", type=float, default=2.0)
    p.add_argument("--seed", type=int, default=0)
    add_view_args(p)
    return p.parse_args(argv)


def _set(text: str | None) -> set[str]:
    return {x.strip() for x in text.split(",") if x.strip()} if text else set()


def wanted(subject: str | None, args) -> bool:
    """--only-subjects / --skip-subjects filter (subjects unknown are kept unless --only)."""
    only, skip = _set(args.only_subjects), _set(args.skip_subjects)
    if only and subject not in only:
        return False
    return subject not in skip


def is_val(subject: str | None, args) -> bool:
    if subject is None:
        return False
    if args.val_subjects:
        return subject in {s.strip() for s in args.val_subjects.split(",")}
    h = int(hashlib.sha1(subject.encode()).hexdigest(), 16) % 1000
    return h < args.val_frac * 1000


def side_hands(kp, ff: FaceFrame, cfg: TextingConfig) -> list[tuple[str, np.ndarray]]:
    """(side, point) per hand in the texting zone; side = the driver's own left / right (pose)."""
    out = []
    if kp is None:
        return out
    for i, side in enumerate(("left", "right")):
        k = np.array(kp, dtype=np.float64)
        k[ARMS[1 - i][1], 2] = 0.0  # hide the other wrist: hand_points then gives this arm only
        out += [(side, h) for h in hand_points(k, cfg) if in_texting_zone(h, ff, cfg)]
    return out


def hand_classes(hands: list[tuple[str, np.ndarray]], lab: str, fh: float,
                 pair_dist: float) -> list[str | None]:
    """Class per zone hand: phone / no_phone / review, None = leave out."""
    if not has_phone(lab):
        return ["no_phone"] * len(hands)
    if len(hands) == 1 or (len(hands) == 2
                           and np.linalg.norm(hands[0][1] - hands[1][1]) < pair_dist * fh):
        return ["phone"] * len(hands)
    side = lab.rsplit("_", 1)[-1]
    if side in ("left", "right"):
        return ["phone" if s == side else None for s, _ in hands]
    return ["review"] * len(hands)


def hand_rows(gray, face, kp, lab: str, cfg: TextingConfig, pair_dist: float) -> list[tuple]:
    """(class, crop) per hand in the zone; class phone / no_phone / review."""
    ff = FaceFrame.from_landmarks(face.landmarks)
    if ff is None:
        return []
    hands = side_hands(kp, ff, cfg)
    return [(cls, hand_crop(gray, h, ff.fh, cfg))
            for cls, (_, h) in zip(hand_classes(hands, lab, ff.fh, pair_dist), hands, strict=True)
            if cls is not None]


def parse_map(text: str | None) -> dict[str, str]:
    if not text:
        raise SystemExit("--images needs --map folder=label,...")
    out = {}
    for item in text.split(","):
        k, _, v = item.partition("=")
        if not v:
            raise SystemExit(f"bad --map item {item!r} (want folder=label)")
        out[k.strip()] = v.strip()
    return out


def from_videos(args, cfg, est) -> list[dict]:
    videos = find_videos(args.inputs)
    if args.inputs and not videos:
        print("no labelled videos found (need a .json timeline or .labels.csv next to each)")
    rows: list[dict] = []
    for vi, video in enumerate(videos):
        tl, subject = load_timeline(video), subject_of(video)
        if not wanted(subject, args):
            continue
        source = args.source or source_of(video)
        split = "val" if is_val(subject, args) else "train"
        sampler = PoseSampler(est, args.every or cfg.pose_dt)
        n0 = len(rows)
        for t, gray, face in frames(video, args):
            lab = label_at(tl, t, args.trim)
            if lab is None or face is None:
                continue
            kp, ran = sampler.sample(t, gray, face_center(face))
            if not ran:
                continue
            for i, (cls, crop) in enumerate(hand_rows(gray, face, kp, lab, cfg, args.pair_dist)):
                rows.append(dict(file=f"{subject}_{video.stem}_{t:08.2f}_{i}.png", split=split,
                                 cls=cls, label=lab, source=source, subject=subject,
                                 video=video.name, t=round(t, 2), hand=i, crop=crop))
        print(f"[{vi + 1}/{len(videos)}] {video.name} ({source}, {subject}, {split}): "
              f"{len(rows) - n0} hand crops", flush=True)
    return rows


def spread(paths: list[Path], n: int) -> list[Path]:
    """At most n paths per folder, evenly spaced through the folder's sorted list."""
    by_dir: dict[Path, list[Path]] = {}
    for p in paths:
        by_dir.setdefault(p.parent, []).append(p)
    out = []
    for files in by_dir.values():
        files.sort()
        if len(files) <= n:
            out += files
        else:
            out += [files[round(i * (len(files) - 1) / (n - 1))] if n > 1 else files[0]
                    for i in range(n)]
    return out


def from_images(args, cfg, est) -> list[dict]:
    if not args.source:
        raise SystemExit("--images needs --source (dataset name)")
    mapping = parse_map(args.map)
    root = Path(args.images)
    rx = re.compile(args.subject_regex) if args.subject_regex else None

    def subject(path: Path) -> str | None:
        m = rx.search(path.as_posix()) if rx else None
        return f"{args.source}_{m.group(1)}" if m else None

    imgs = [p for p in find_images(root) if p.parent.name in mapping and wanted(subject(p), args)]
    if args.max_per_folder:
        imgs = spread(imgs, args.max_per_folder)
    skipped = sorted({p.parent.name for p in find_images(root)} - set(mapping))
    if skipped:
        print("folders not in --map (skipped):", skipped)
    rows: list[dict] = []
    no_face = 0
    misses: list[Path] = []
    faces = ImageFaces(args)  # one face mesh for all images (see ImageFaces)
    try:
        for k, path in enumerate(imgs):
            lab, subj = mapping[path.parent.name], subject(path)
            gray, face = faces(path)
            if face is None:
                no_face += 1
                misses.append(path)
                continue
            kp = est(gray, face_center(face))
            for i, (cls, crop) in enumerate(hand_rows(gray, face, kp, lab, cfg, args.pair_dist)):
                uid = hashlib.sha1(path.as_posix().encode()).hexdigest()[:8]  # same stem, 2 dirs
                name = f"{args.source}_{path.parent.name}_{path.stem}_{uid}_{i}.png"
                rows.append(dict(file=name,
                                 split="val" if is_val(subj, args) else "train", cls=cls,
                                 label=lab, source=args.source, subject=subj or "",
                                 video=path.name, t="", hand=i, crop=crop))
            if (k + 1) % 200 == 0 or k + 1 == len(imgs):
                print(f"[{k + 1}/{len(imgs)}] images, {len(rows)} hand crops, {no_face} without a "
                      "face", flush=True)
    finally:
        faces.close()
    if misses:
        by = Counter(f"{p.parent.name} ({mapping[p.parent.name]})" for p in misses)
        tot = Counter(f"{p.parent.name} ({mapping[p.parent.name]})" for p in imgs)
        print("no face, per class folder:",
              ", ".join(f"{k} {by[k]}/{tot[k]}" for k in sorted(tot) if by[k]))
        out = Path(args.out)
        out.mkdir(parents=True, exist_ok=True)
        (out / "no_face.txt").write_text("\n".join(str(p) for p in misses) + "\n", encoding="utf8")
        print(f"list of those images: {out / 'no_face.txt'}")
    return rows


def balance(rows: list[dict], ratio: float, seed: int) -> list[dict]:
    """Cut plain "normal" negatives to ratio x positives per split (hard negatives stay)."""
    rng = random.Random(seed)
    keep = []
    for split in ("train", "val"):
        part = [r for r in rows if r["split"] == split]
        pos = sum(r["cls"] == "phone" for r in part)
        normal = [r for r in part if r["cls"] == "no_phone" and r["label"] == "normal"]
        rest = [r for r in part if not (r["cls"] == "no_phone" and r["label"] == "normal")]
        hard = sum(r["cls"] == "no_phone" for r in rest)
        room = max(0, int(ratio * pos) - hard)
        keep += rest + rng.sample(normal, min(room, len(normal)))
    return keep


def main(argv=None) -> int:
    args = parse_args(argv)
    if not args.inputs and not args.images:
        print("give recording folders / videos, or --images")
        return 2
    cfg = load_texting_config(args.texting_config)
    pcfg = load_pipeline_config(args.config, args.profile)
    est = ncnn_pose_estimator(pcfg.pose.weights, pcfg.pose.imgsz, 4)
    rows = from_videos(args, cfg, est) if args.inputs else []
    if args.images:
        rows += from_images(args, cfg, est)
    keep = balance(rows, args.neg_ratio, args.seed)

    out = Path(args.out)
    for r in keep:
        d = out / "review" if r["cls"] == "review" else out / r["split"] / r["cls"]
        d.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(d / r["file"]), r.pop("crop"))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "manifest.csv", "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=FIELDS)
        w.writeheader()
        w.writerows(keep)
    counts = Counter((r["split"], r["cls"]) for r in keep)
    print("crops:", dict(sorted(counts.items())))
    print("by source:", dict(Counter((r["source"], r["cls"]) for r in keep)))
    subjects = {(r["split"], r["subject"]) for r in keep if r["subject"]}
    print("subjects: train", sorted(s for sp, s in subjects if sp == "train"),
          "val", sorted(s for sp, s in subjects if sp == "val"))
    if not counts.get(("val", "phone")):
        print("note: no val positives in this folder (fine if another source provides val)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
