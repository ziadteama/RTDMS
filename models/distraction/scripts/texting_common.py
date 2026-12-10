"""Shared by texting_build_dataset.py and texting_eval.py: labelled recordings -> driver view +
face per frame, with the same view settings the Pi stream uses (no fisheye rectify, full frame).

Labels: the recording's .json sidecar from record.py --guided ("timeline": start / end / label),
written the same way by texting_convert_dmd.py (plus "source": "dmd"), or a <video>.labels.csv
next to it with columns start,end,label (seconds) for hand-labelled clips.

Still images (class-folder datasets): image_face() runs the same face mesh on one picture.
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
IMAGE_EXT = (".jpg", ".jpeg", ".png", ".bmp")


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


def _sidecar(video: Path) -> dict:
    meta = video.with_suffix(".json")
    return json.loads(meta.read_text(encoding="utf8")) if meta.is_file() else {}


def subject_of(video: Path) -> str:
    s = _sidecar(video).get("subject")
    return str(s) if s else video.stem.split("_")[0]


def source_of(video: Path) -> str:
    """Where a clip comes from (dmd, own, ...): own recordings have no "source" key."""
    return str(_sidecar(video).get("source") or "own")


def label_at(timeline: list[tuple[float, float, str]], t: float, trim: float) -> str | None:
    """Segment label at t; None within `trim` s of a segment edge (the subject is still moving
    into / out of the pose) or outside every segment."""
    for a, b, lab in timeline:
        if a <= t < b:
            return lab if a + trim <= t < b - trim else None
    return None


def frames(video: Path, args) -> Iterator[tuple[float, np.ndarray, FaceObservation | None]]:
    """(t in video seconds, gray driver view, face) per frame."""
    c = load_pipeline_config(args.config, args.profile).capture
    src = open_source(c.width, c.height, c.fps, video=str(video), realtime=False)
    src.start()
    rot = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
           270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(args.rotate)
    size = src.size[::-1] if args.rotate in (90, 270) else src.size
    pipe = make_pipeline(args, size)  # no release head-down rule, no box detector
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
        pipe.close()


def make_pipeline(args, size: tuple[int, int], driver_lock: bool | None = None
                  ) -> DistractionPipeline:
    pcfg = load_pipeline_config(args.config, args.profile)
    rcfg = load_rules_config(args.rules)
    rcfg.simple.texting = False
    if not args.rectify:
        pcfg.rectify.enabled = False
        pcfg.roi.rect = None
    if driver_lock is not None:
        pcfg.facemesh.driver_lock = driver_lock
    return DistractionPipeline(pcfg, rcfg, size, detector=_NoDetector())


def image_face(path: Path, args) -> tuple[np.ndarray | None, FaceObservation | None]:
    """One still image -> (gray driver view, face). The face cropper searches one tile per
    frame and the driver lock needs a full cycle, so the image is fed as a short still 'video'
    to a fresh pipeline until the face mesh returns a face. The lock can refuse a still with
    two faces in it; then the search is repeated without the lock (first face found)."""
    img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    if img is None:
        return None, None
    h, w = img.shape[:2]
    v = img
    for lock in (None, False):
        pipe = make_pipeline(args, (w, h), lock)
        try:
            n = 2 * len(pipe.facemesh.cropper.tiles) + 4 if pipe.facemesh is not None else 1
            for i in range(n):
                res = pipe.process(img, i / 15)
                v = res.view if res.view.ndim == 2 else cv2.cvtColor(res.view,
                                                                     cv2.COLOR_BGR2GRAY)
                if res.face is not None:
                    return v, res.face
        finally:
            pipe.close()
    return v, None


def find_images(root: Path) -> list[Path]:
    return sorted(q for q in root.rglob("*") if q.suffix.lower() in IMAGE_EXT)


def face_center(face: FaceObservation | None) -> np.ndarray | None:
    return None if face is None else (face.landmarks[10] + face.landmarks[152]) / 2
