"""Shared by texting_build_dataset.py and texting_eval.py: labelled recordings -> driver view +
face per frame, with the same view settings the Pi stream uses (no fisheye rectify, full frame).

Labels: the recording's .json sidecar from record.py --guided ("timeline": start / end / label),
written the same way by texting_convert_dmd.py (plus "source": "dmd"), or a <video>.labels.csv
next to it with columns start,end,label (seconds) for hand-labelled clips.

Still images (class-folder datasets): ImageFaces runs the same face mesh on single pictures.
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from collections.abc import Callable, Iterator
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


def segment_timelines(segments, map_label=lambda x: x) -> dict[Path, tuple[str, list[dict]]]:
    """datasets.Segment list -> {video: (subject, timeline sorted by start)}; empty spans
    dropped."""
    by: dict[Path, list[dict]] = {}
    subj: dict[Path, str] = {}
    for s in segments:
        if s.end_s > s.start_s:
            by.setdefault(s.video, []).append(dict(start=round(s.start_s, 2),
                                                   end=round(s.end_s, 2),
                                                   label=map_label(s.label)))
            subj[s.video] = s.driver
    return {v: (subj[v], sorted(tl, key=lambda x: x["start"])) for v, tl in by.items()}


def write_sidecars(tls: dict[Path, tuple[str, list[dict]]], source: str, dry_run: bool
                   ) -> tuple[int, int, dict[str, float]]:
    """Write <video>.json {subject, source, timeline}; a sidecar from another source (record.py)
    is never overwritten. -> (written, kept, seconds per label)."""
    secs: dict[str, float] = {}
    written = kept = 0
    for video, (subject, tl) in sorted(tls.items()):
        for seg in tl:
            secs[seg["label"]] = secs.get(seg["label"], 0.0) + seg["end"] - seg["start"]
        side = video.with_suffix(".json")
        if side.is_file():
            old = json.loads(side.read_text(encoding="utf8"))
            if old.get("source") not in (None, source):
                kept += 1
                continue
        if not dry_run:
            side.write_text(json.dumps(dict(subject=subject, source=source, timeline=tl),
                                       indent=1), encoding="utf8")
        written += 1
    return written, kept, secs


def print_split(subjects: list[str], split: dict[str, str], names: dict[str, str]) -> None:
    """PowerShell lines like $sval = "a,b" for each split name -> variable."""
    for name, var in names.items():
        print(f'{var} = "{",".join(s for s in subjects if split.get(s) == name)}"')
    missing = [s for s in subjects if s not in split]
    if missing:
        print("not in the split file (go to train):", missing)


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


def frames(video: Path, args, keep: Callable[[float], bool] | None = None
           ) -> Iterator[tuple[float, np.ndarray, FaceObservation | None]]:
    """(t in video seconds, gray driver view, face) per frame. args.stride N (default 1) runs the
    face mesh on every Nth frame only; frames where keep(t) is False are skipped undecoded."""
    c = load_pipeline_config(args.config, args.profile).capture
    src = open_source(c.width, c.height, c.fps, video=str(video), realtime=False)
    src.start()
    rot = {90: cv2.ROTATE_90_CLOCKWISE, 180: cv2.ROTATE_180,
           270: cv2.ROTATE_90_COUNTERCLOCKWISE}.get(args.rotate)
    size = src.size[::-1] if args.rotate in (90, 270) else src.size
    pipe = make_pipeline(args, size)  # no release head-down rule, no box detector
    stride = max(1, int(getattr(args, "stride", 1) or 1))
    try:
        while True:
            i = round(src.next_t * src.fps)
            if i % stride or (keep is not None and not keep(src.next_t)):
                if not src.skip():
                    return
                continue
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


def make_pipeline(args, size: tuple[int, int], driver_lock: bool | None = None,
                  facemesh: dict | None = None) -> DistractionPipeline:
    pcfg = load_pipeline_config(args.config, args.profile)
    rcfg = load_rules_config(args.rules)
    rcfg.simple.texting = False
    if not args.rectify:
        pcfg.rectify.enabled = False
        pcfg.roi.rect = None
    if driver_lock is not None:
        pcfg.facemesh.driver_lock = driver_lock
    for k, v in (facemesh or {}).items():
        setattr(pcfg.facemesh, k, v)
    return DistractionPipeline(pcfg, rcfg, size, detector=_NoDetector())


class ImageFaces:
    """Face mesh on still images, reusing ONE pipeline per (image size, driver lock) for all of
    them. Creating and closing a MediaPipe landmarker per image (tens of thousands of times)
    failed on Windows with "Failed to allocate tensors"; reuse avoids that and is faster.

    Per image: a black frame first (MediaPipe's VIDEO mode would otherwise keep tracking the
    previous image's face), the cropper / driver lock reset to a fresh search, then the image fed
    as a short still 'video' until the face mesh returns a face. Passes, until one finds a face:
    the live settings (driver lock, search region = top of the view); no lock, whole image (the
    lock can refuse a still with two faces; another dataset's camera can put the face lower);
    no lock, whole image with bigger tiles (a face too large for the live tiles)."""

    PASSES = (
        (None, {}),
        (False, {"search_region": [0.0, 0.0, 1.0, 1.0]}),
        (False, {"search_region": [0.0, 0.0, 1.0, 1.0], "search_tile": 0.8}),
    )

    def __init__(self, args):
        self.args = args
        self.pipes: dict[tuple, DistractionPipeline] = {}
        self.t = 0.0

    def _pipe(self, size: tuple[int, int], k: int) -> DistractionPipeline:
        if (size, k) not in self.pipes:
            lock, fm = self.PASSES[k]
            self.pipes[(size, k)] = make_pipeline(self.args, size, lock, fm)
        return self.pipes[(size, k)]

    def _step(self, pipe: DistractionPipeline, img: np.ndarray):
        self.t += 1 / 15
        return pipe.process(img, self.t)

    @staticmethod
    def _reset(pipe: DistractionPipeline) -> None:
        fm = pipe.facemesh
        if fm is None:
            return
        c = fm.cropper
        c.tracking, c._k, c._misses, c.box = False, 0, 0, c.tiles[0]
        fm._tiles_seen = 0
        if fm.lock is not None:
            old = fm.lock
            fm.lock = type(old)(old.region, old.relock_after_s, old.max_jump, old.max_scale)

    def __call__(self, path: Path) -> tuple[np.ndarray | None, FaceObservation | None]:
        img = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
        if img is None:
            return None, None
        h, w = img.shape[:2]
        v = img
        for k in range(len(self.PASSES)):
            pipe = self._pipe((w, h), k)
            self._step(pipe, np.zeros_like(img))  # drop MediaPipe's tracking of the last image
            self._reset(pipe)
            n = 2 * len(pipe.facemesh.cropper.tiles) + 4 if pipe.facemesh is not None else 1
            for _ in range(n):
                res = self._step(pipe, img)
                v = res.view if res.view.ndim == 2 else cv2.cvtColor(res.view,
                                                                     cv2.COLOR_BGR2GRAY)
                if res.face is not None:
                    return v, res.face
        return v, None

    def close(self) -> None:
        for pipe in self.pipes.values():
            pipe.close()
        self.pipes.clear()


def find_images(root: Path) -> list[Path]:
    return sorted(q for q in root.rglob("*") if q.suffix.lower() in IMAGE_EXT)


def face_center(face: FaceObservation | None) -> np.ndarray | None:
    return None if face is None else (face.landmarks[10] + face.landmarks[152]) / 2
