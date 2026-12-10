#!/usr/bin/env python3
"""Texting v3, step 1: labelled recordings -> hand-crop dataset (phone / no_phone).

    python scripts/texting_build_dataset.py data/recordings --val-subjects P04,P09
    python scripts/texting_build_dataset.py data/recordings --val-frac 0.2   # subjects by hash

Runs the live face mesh + YOLO26n-pose on every recording (record.py --guided texting, or any
video with a .labels.csv), keeps the hands inside the texting zone and saves each hand as the
exact crop the Pi classifies (texting.hand_crop). Label of a crop, from the segment label:

- texting* / phone_hold*: one hand in the zone -> phone; two hands close together (on the same
  phone, < --pair-dist face heights apart) -> both phone; two hands apart -> review/ (one may be
  on the wheel: sort by hand into phone/ or no_phone/, or leave out);
- any other label -> no_phone. Plain "normal" negatives are cut to --neg-ratio x the positives;
  the hard negatives (neg_*, phone_call, ...) are all kept.

Split is BY SUBJECT (never by frame). Output: <out>/{train,val}/{phone,no_phone}/*.png,
<out>/review/*.png, <out>/manifest.csv. Look at a sample of each folder before training
(scripts/crop_sheets.py or an image viewer): weak labels are the usual reason a model fails.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import random
import sys
from collections import Counter
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))

from texting_common import (  # noqa: E402
    add_view_args,
    face_center,
    find_videos,
    frames,
    has_phone,
    label_at,
    load_timeline,
    subject_of,
)

from rtdms_distraction.config import load_pipeline_config  # noqa: E402
from rtdms_distraction.texting import (  # noqa: E402
    FaceFrame,
    PoseSampler,
    hand_crop,
    load_texting_config,
    ncnn_pose_estimator,
    zone_hands,
)


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("inputs", nargs="+", help="recording folders or video files")
    p.add_argument("--out", default="data/texting_hands")
    p.add_argument("--val-subjects", help="comma-separated subjects for val")
    p.add_argument("--val-frac", type=float, default=0.2,
                   help="without --val-subjects: this share of subjects (by name hash) is val")
    p.add_argument("--trim", type=float, default=1.0, help="skip s at each segment edge")
    p.add_argument("--every", type=float, help="seconds between samples (default pose_dt)")
    p.add_argument("--pair-dist", type=float, default=0.8)
    p.add_argument("--neg-ratio", type=float, default=2.0)
    add_view_args(p)
    return p.parse_args(argv)


def is_val(subject: str, args) -> bool:
    if args.val_subjects:
        return subject in {s.strip() for s in args.val_subjects.split(",")}
    h = int(hashlib.sha1(subject.encode()).hexdigest(), 16) % 1000
    return h < args.val_frac * 1000


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_texting_config(args.texting_config)
    pcfg = load_pipeline_config(args.config, args.profile)
    videos = find_videos(args.inputs)
    if not videos:
        print("no labelled videos found (need a .json timeline or .labels.csv next to each)")
        return 1
    out = Path(args.out)
    est = ncnn_pose_estimator(pcfg.pose.weights, pcfg.pose.imgsz, 4)
    rows: list[dict] = []
    for vi, video in enumerate(videos):
        tl, subject = load_timeline(video), subject_of(video)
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
            ff = FaceFrame.from_landmarks(face.landmarks)
            hands, _ = zone_hands(kp, ff, cfg)
            if ff is None or not hands:
                continue
            if has_phone(lab):
                close = len(hands) == 2 and \
                    np.linalg.norm(hands[0] - hands[1]) < args.pair_dist * ff.fh
                cls = "phone" if len(hands) == 1 or close else "review"
            else:
                cls = "no_phone"
            for i, h in enumerate(hands):
                name = f"{subject}_{video.stem}_{t:08.2f}_{i}.png"
                rows.append(dict(file=name, split=split, cls=cls, label=lab, subject=subject,
                                 video=video.name, t=round(t, 2), hand=i,
                                 crop=hand_crop(gray, h, ff.fh, cfg)))
        print(f"[{vi + 1}/{len(videos)}] {video.name} ({subject}, {split}): "
              f"{len(rows) - n0} hand crops", flush=True)

    # cut plain "normal" negatives to neg_ratio x positives per split (hard negatives stay)
    rng = random.Random(0)
    keep = []
    for split in ("train", "val"):
        part = [r for r in rows if r["split"] == split]
        pos = sum(r["cls"] == "phone" for r in part)
        normal = [r for r in part if r["cls"] == "no_phone" and r["label"] == "normal"]
        rest = [r for r in part if not (r["cls"] == "no_phone" and r["label"] == "normal")]
        hard = sum(r["cls"] == "no_phone" for r in rest)
        room = max(0, int(args.neg_ratio * pos) - hard)
        keep += rest + rng.sample(normal, min(room, len(normal)))

    for r in keep:
        d = out / "review" if r["cls"] == "review" else out / r["split"] / r["cls"]
        d.mkdir(parents=True, exist_ok=True)
        cv2.imwrite(str(d / r["file"]), r.pop("crop"))
    out.mkdir(parents=True, exist_ok=True)
    with open(out / "manifest.csv", "w", encoding="utf8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=["file", "split", "cls", "label", "subject", "video",
                                          "t", "hand"])
        w.writeheader()
        w.writerows(keep)
    counts = Counter((r["split"], r["cls"]) for r in keep)
    print("crops:", dict(sorted(counts.items())))
    subjects = Counter((r["split"], r["subject"]) for r in keep)
    print("subjects: train", sorted({s for (sp, s) in subjects if sp == "train"}),
          "val", sorted({s for (sp, s) in subjects if sp == "val"}))
    if not counts.get(("val", "phone")):
        print("WARNING: no val positives: choose --val-subjects that include texting clips")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
