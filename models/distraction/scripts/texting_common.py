"""Shared by texting_build_dataset.py and texting_eval.py: labelled recordings -> driver view +
face per frame, with the same view settings the Pi stream uses (no fisheye rectify, full frame).

Labels: the recording's .json sidecar from record.py --guided ("timeline": start / end / label),
or a <video>.labels.csv next to it with columns start,end,label (seconds) for hand-labelled clips.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Iterator
from pathlib import Path

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_distraction.capture import open_source  # noqa: E402
from rtdms_distraction.config import load_pipeline_config, load_rules_config  # noqa: E402
from rtdms_distraction.pipeline import DistractionPipeline  # noqa: E402
from rtdms_distraction.types import FaceObservation  # noqa: E402

VIDEO_EXT = (".mp4", ".avi", ".mkv", ".mov")


def is_texting(label: str) -> bool:
    return label.startswith("texting")


def has_phone(label: str) -> bool:
    """A phone is in the driver's hand below the chin (not at the ear)."""
    return is_texting(label) or label.startswith("phone_hold")


class _NoDetector:
    def detect(self, view):
        return []


def add_view_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--config", help="pipeline.yaml (default configs/pipeline.yaml)")
    p.add_argument("--profile", help="configs/profiles/<name>.yaml merged over the config")
    p.add_argument("--rules", help="rules.yaml (default configs/rules.yaml)")
    p.add_argument("--rectify", action="store_true",
                   help="fisheye rectify + ROI like the config (default: as the Pi stream runs, "
                        "--no-rectify --roi full)")
    p.add_argument("--rotate", type=int, choices=[0, 90, 180, 270], default=0)
    p.add_argument("--texting-config", help="texting v3 config (default configs/texting.yaml)")
    p.add_argument("--model", help="override the texting model path from the config")


def find_videos(paths: list[str]) -> list[Path]:
    out: list[Path] = []
    for s in paths:
        p = Path(s)
        if p.is_dir():
            out += sorted(q for q in p.rglob("*") if q.suffix.lower() in VIDEO_EXT)
        elif p.suffix.lower() in VIDEO_EXT:
            out.append(p)
    return [v for v in out if load_timeline(v)]


def load_timeline(video: Path) -> list[tuple[float, float, str]]:
    csv_path = video.with_suffix(".labels.csv")
    if csv_path.is_file():
        with open(csv_path, encoding="utf8", newline="") as f:
            return [(float(r["start"]), float(r["end"]), r["label"].strip())
                    for r in csv.DictReader(f)]
    meta = video.with_suffix(".json")
    if meta.is_file():
        tl = json.loads(meta.read_text(encoding="utf8")).get("timeline") or []
        return [(float(s["start"]), float(s["end"]), str(s["label"])) for s in tl]
    return []


def subject_of(video: Path) -> str:
    meta = video.with_suffix(".json")
    if meta.is_file():
        s = json.loads(meta.read_text(encoding="utf8")).get("subject")
        if s:
            return str(s)
    return video.stem.split("_")[0]


def label_at(timeline: list[tuple[float, float, str]], t: float, trim: float) -> str | None:
    """Segment label at t; None within `trim` s of a segment edge (the subject is still moving
    into / out of the pose) or outside every segment."""
    for a, b, lab in timeline:
        if a <= t < b:
            return lab if a + trim <= t < b - trim else None
    return None


def frames(video: Path, args) -> Iterator[tuple[float, np.ndarray, FaceObservation | None]]:
    """(t in video seconds, gray driver view, face) per frame."""
    pcfg = load_pipeline_config(args.config, args.profile)
    rcfg = load_rules_config(args.rules)
    rcfg.simple.texting = False  # no release head-down rule: its pose model is not needed
    if not args.rectify:
        pcfg.rectify.enabled = False
        pcfg.roi.rect = None
    c = pcfg.capture
    src = open_source(c.width, c.height, c.fps, video=str(video), realtime=False)
    src.start()
    rot = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
           270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(args.rotate)
    size = src.size[::-1] if args.rotate in (90, 270) else src.size
    pipe = DistractionPipeline(pcfg, rcfg, size, detector=_NoDetector())
    try:
        while True:
            gray, t = src.read()
            if gray is None:
                return
            if rot is not None:
                gray = cv2.rotate(gray, rot)
            res = pipe.process(gray, t)
            v = res.view if res.view.ndim == 2 else cv2.cvtColor(res.view, cv2.COLOR_BGR2GRAY)
            yield t, v, res.face
    finally:
        src.stop()


def face_center(face: FaceObservation | None) -> np.ndarray | None:
    return None if face is None else (face.landmarks[10] + face.landmarks[152]) / 2
