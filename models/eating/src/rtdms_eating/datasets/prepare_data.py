"""Plan, extract and summarize the eating dataset."""

import csv
import hashlib
import json
import logging
import os
from collections import defaultdict
from collections.abc import Iterable, Iterator
from contextlib import ExitStack, closing
from dataclasses import asdict, dataclass, replace
from math import ceil, isfinite
from multiprocessing import Pool
from pathlib import Path
from statistics import median
from typing import cast

import cv2

from rtdms_eating.config import ConfigError, _read, _Section, load_face_roi_params
from rtdms_eating.datasets.face_roi import FaceRoiParams, calibrate_face_roi, sample_video
from rtdms_eating.datasets.preprocessing import (
    NIR_WEIGHTS,
    Channels,
    RoiConfig,
    compute_roi,
    crop_and_resize,
    rgb_to_nir_gray,
    to_gray,
    validate_nir_weights,
)
from rtdms_eating.datasets.sources import (
    CLASSES,
    DEFAULT_APPROACH_WINDOW_S,
    EATSENSE_APPROACH,
    EBDD_LABELS,
    Inventory,
    Recording,
    Segment,
    dad_clips,
    dna_mirror_clips,
    driveandact_segments,
    driveandact_split,
    eatsense_events,
    eatsense_segments,
    eatsense_split,
    ebdd_recordings,
    ebdd_split,
    syndd_segments,
)

SPLITS = ("train", "val", "test")
FRAME_FIELDS = [
    "path",
    "source",
    "driver",
    "split",
    "video",
    "segment_id",
    "t_s",
    "label",
    "source_label",
    "modality",
]
SEGMENT_FIELDS = [
    "source",
    "kind",
    "driver",
    "split",
    "video",
    "segment_id",
    "start_s",
    "end_s",
    "label",
    "source_label",
]
ROI_FIELDS = [
    "video",
    "driver",
    "ok",
    "reason",
    "n_detections",
    "box",
    "face_h_px",
    "crop_side_px",
    "fallback_used",
    "dropped",
]
MANIFESTS = {
    "train": (("frames", "train"), ("frames", "val")),
    "eval": (("streams", "val"), ("streams", "test")),
}
EPS = 1e-9
DEFAULT_EOF_TOLERANCE_S = 2.0
FALLBACK_DROP_REASON = "dropped: face calibration fallback"


@dataclass(frozen=True, kw_only=True)
class ExtractionConfig:
    out_root: Path
    sample_fps_train: float
    sample_fps_eval: float
    edge_trim_s: float
    jpeg_quality: int
    workers: int
    eof_tolerance_s: float = DEFAULT_EOF_TOLERANCE_S
    face_roi: FaceRoiParams | None = None


@dataclass(frozen=True)
class DataConfig(ExtractionConfig):
    syndd_root: Path
    syndd_view: str
    syndd_roi: RoiConfig
    syndd_labels: dict[int, str]
    skip: set[int]
    dad_root: Path
    dad_view: str
    dad_roi: RoiConfig
    dad_labels: dict[str, str]
    dad_fps: float
    split_file: Path
    syndd_nir_weights: Channels | None = None
    dad_nir_weights: Channels | None = None


@dataclass(frozen=True)
class EatSenseConfig(ExtractionConfig):
    labels_dir: Path
    videos_dir: Path
    test_labels_dir: Path
    test_videos_dir: Path
    mapping: dict[str, str]
    roi: RoiConfig
    nir_weights: Channels | None
    seed: int
    val_fraction: float
    merge_gap_s: float
    approach_window_s: float = DEFAULT_APPROACH_WINDOW_S
    drop_fallback_videos: bool = False


@dataclass(frozen=True)
class EbddConfig(ExtractionConfig):
    root: Path
    labels: dict[str, str]
    roi: RoiConfig
    nir_weights: Channels | None
    seed: int
    use_for_train: bool


@dataclass(frozen=True)
class DriveActConfig(ExtractionConfig):
    annotations_csv: Path
    videos_dir: Path
    split_dir: Path
    mapping: dict[str, str]
    roi: RoiConfig
    nir_weights: Channels | None
    merge_gap_s: float = 3.0
    drop_fallback_videos: bool = False


@dataclass(frozen=True)
class DnaMirrorConfig(ExtractionConfig):
    clips_root: Path
    mapping: dict[str, str]
    roi: RoiConfig
    nir_weights: Channels | None
    seed: int
    val_fraction: float
    split_file: Path | None = None


def _nir_weights(section: _Section) -> Channels | None:
    mode = (
        section.choice("color_to_gray", "luma", "nir_red")
        if "color_to_gray" in section.values
        else "luma"
    )
    if mode == "luma":
        if "weights" in section.values:
            raise ConfigError(f"{section.field('weights')}: requires color_to_gray: nir_red")
        return None
    weights = (
        cast("Channels", section.vector("weights", 3))
        if "weights" in section.values
        else NIR_WEIGHTS
    )
    try:
        validate_nir_weights(weights)
    except ValueError as exc:
        raise ConfigError(f"{section.field('weights')}: {exc}") from exc
    return weights


def _labels(section: _Section, key_type: type) -> dict:
    values = section.values["labels"]
    if (
        not isinstance(values, dict)
        or not values
        or any(type(key) is not key_type or value not in CLASSES for key, value in values.items())
    ):
        raise ConfigError(f"{section.field('labels')}: invalid label map")
    return values


def _roi(section: _Section, mode: str) -> RoiConfig:
    roi = section.section("roi", "mode box margin square")
    roi.choice("mode", mode)
    x0, y0, x1, y1 = roi.vector("box", 4)
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ConfigError(f"{roi.field('box')}: expected an ordered box in [0, 1]")
    return RoiConfig(mode, (x0, y0, x1, y1), roi.number("margin"), roi.boolean("square"))


def _activity_mapping(section: _Section, name: str) -> dict[str, str]:
    mapping = {}
    classes = (*CLASSES, "SKIP")
    labels = section.section("mapping", " ".join(classes))
    for label in classes:
        actions = labels.values[label]
        if not isinstance(actions, list) or any(
            not isinstance(action, str) or not action.strip() for action in actions
        ):
            raise ConfigError(f"{labels.field(label)}: expected a list of action names")
        for action in actions:
            if action in mapping:
                raise ConfigError(f"{name} appears more than once: {action!r}")
            mapping[action] = label
    return mapping


def load_data_config(
    path: Path,
) -> DataConfig | EatSenseConfig | EbddConfig | DriveActConfig | DnaMirrorConfig:
    path = path.resolve()
    root = _read(
        path,
        "out_root sample_fps_train sample_fps_eval edge_trim_s jpeg_quality workers",
        "syndd dad split_file eatsense ebdd driveandact dna_mirror eof_tolerance_s",
    )
    out_root = root.path("out_root", path.parent)
    quality = root.integer("jpeg_quality")
    if quality > 100:
        raise ConfigError("jpeg_quality must be in [1, 100]")
    settings = {
        "out_root": out_root,
        "sample_fps_train": root.number("sample_fps_train", maximum=1000, positive=True),
        "sample_fps_eval": root.number("sample_fps_eval", maximum=1000, positive=True),
        "edge_trim_s": root.number("edge_trim_s"),
        "jpeg_quality": quality,
        "workers": root.integer("workers"),
        "eof_tolerance_s": root.number("eof_tolerance_s")
        if "eof_tolerance_s" in root.values
        else DEFAULT_EOF_TOLERANCE_S,
    }
    legacy = {"syndd", "dad", "split_file"}
    if "dna_mirror" in root.values:
        if (legacy | {"eatsense", "ebdd", "driveandact"}) & root.values.keys():
            raise ConfigError("Use a mirror-only extraction config and merge its manifests")
        mirror = root.section(
            "dna_mirror",
            "clips_root mapping roi seed",
            "val_fraction color_to_gray weights split_file",
        )
        clips_root = mirror.path("clips_root", path.parent)
        _check_output_root(out_root, (clips_root,))
        split_file = (
            mirror.path("split_file", path.parent) if "split_file" in mirror.values else None
        )
        fraction = mirror.number("val_fraction", maximum=1) if split_file is None else 0.15
        if fraction == 1:
            raise ConfigError("dna_mirror.val_fraction must be below 1")
        return DnaMirrorConfig(
            **settings,
            clips_root=clips_root,
            mapping=_activity_mapping(mirror, "Drive&Act activity"),
            roi=_roi(mirror, "static"),
            nir_weights=_nir_weights(mirror),
            seed=mirror.integer("seed", minimum=0),
            val_fraction=fraction,
            split_file=split_file,
        )
    if "driveandact" in root.values:
        if (legacy | {"eatsense", "ebdd"}) & root.values.keys():
            raise ConfigError("Use a Drive&Act-only extraction config and merge its manifests")
        dna = root.section(
            "driveandact",
            "annotations_csv videos_dir split_dir mapping face_roi",
            "color_to_gray weights roi merge_gap_s drop_fallback_videos",
        )
        paths = {
            key: dna.path(key, path.parent)
            for key in ("annotations_csv", "videos_dir", "split_dir")
        }
        _check_output_root(out_root, paths.values())
        return DriveActConfig(
            **settings,
            **paths,
            mapping=_activity_mapping(dna, "Drive&Act activity"),
            roi=_roi(dna, "static")
            if "roi" in dna.values
            else RoiConfig("static", (0, 0, 1, 1), margin=0, square=False),
            nir_weights=_nir_weights(dna),
            face_roi=load_face_roi_params(dna, "face_roi", path.parent),
            merge_gap_s=dna.number("merge_gap_s") if "merge_gap_s" in dna.values else 3.0,
            drop_fallback_videos="drop_fallback_videos" in dna.values
            and dna.boolean("drop_fallback_videos"),
        )
    if "ebdd" in root.values:
        if (legacy | {"eatsense"}) & root.values.keys():
            raise ConfigError("Use an EBDD-only extraction config and merge its manifests")
        ebdd = root.section(
            "ebdd", "root labels roi face_roi seed", "color_to_gray weights use_for_train"
        )
        input_root = ebdd.path("root", path.parent)
        _check_output_root(out_root, (input_root,))
        labels = _labels(ebdd, str)
        expected = {label: "EATING" if label == "EATING" else "NORMAL" for label in EBDD_LABELS}
        if labels != expected:
            raise ConfigError(
                "ebdd.labels must map EATING to EATING and all other EBDD labels to NORMAL"
            )
        return EbddConfig(
            **settings,
            root=input_root,
            labels=labels,
            roi=_roi(ebdd, "static"),
            face_roi=load_face_roi_params(ebdd, "face_roi", path.parent),
            nir_weights=_nir_weights(ebdd),
            seed=ebdd.integer("seed", minimum=0),
            use_for_train=ebdd.boolean("use_for_train")
            if "use_for_train" in ebdd.values
            else False,
        )
    if "eatsense" in root.values:
        if legacy & root.values.keys():
            raise ConfigError("Use an EatSense-only extraction config and merge its manifests")
        eat = root.section(
            "eatsense",
            "labels_dir videos_dir test_labels_dir test_videos_dir mapping face_roi seed val_fraction",
            "color_to_gray weights roi merge_gap_s context_labels approach_window_s "
            "drop_fallback_videos",
        )
        directories = {
            key: eat.path(key, path.parent)
            for key in ("labels_dir", "videos_dir", "test_labels_dir", "test_videos_dir")
        }
        _check_output_root(out_root, directories.values())
        mapping = _activity_mapping(eat, "EatSense Action")
        context_labels = eat.values.get("context_labels", {})
        if context_labels not in ({}, {EATSENSE_APPROACH: "approach"}):
            raise ConfigError(
                f"{eat.field('context_labels')}: expected {EATSENSE_APPROACH!r}: approach"
            )
        if context_labels:
            if EATSENSE_APPROACH in mapping:
                raise ConfigError(f"EatSense Action appears more than once: {EATSENSE_APPROACH!r}")
            mapping.update(context_labels)
        fraction = eat.number("val_fraction", maximum=1, positive=True)
        if fraction == 1:
            raise ConfigError("eatsense.val_fraction must be below 1")
        return EatSenseConfig(
            **settings,
            **directories,
            mapping=mapping,
            roi=_roi(eat, "static")
            if "roi" in eat.values
            else RoiConfig(
                "static",
                (0, 0, 1, 1),
                margin=0,
                square=False,
            ),
            nir_weights=_nir_weights(eat),
            face_roi=load_face_roi_params(eat, "face_roi", path.parent),
            seed=eat.integer("seed", minimum=0),
            val_fraction=fraction,
            merge_gap_s=eat.number("merge_gap_s") if "merge_gap_s" in eat.values else 3.0,
            approach_window_s=eat.number("approach_window_s")
            if "approach_window_s" in eat.values
            else DEFAULT_APPROACH_WINDOW_S,
            drop_fallback_videos="drop_fallback_videos" in eat.values
            and eat.boolean("drop_fallback_videos"),
        )
    if missing := legacy - root.values.keys():
        raise ConfigError(f"{path}: missing keys {', '.join(sorted(missing))}")
    syndd = root.section(
        "syndd", "root view roi labels skip", "roi_mode face_roi color_to_gray weights"
    )
    roi_mode = (
        syndd.choice("roi_mode", "static", "face_calibrated")
        if "roi_mode" in syndd.values
        else "static"
    )
    if (roi_mode == "face_calibrated") != ("face_roi" in syndd.values):
        raise ConfigError("syndd.face_roi is required exactly when roi_mode is face_calibrated")
    dad = root.section("dad", "root view roi labels fps", "color_to_gray weights")
    syndd_labels = _labels(syndd, int)
    skip = syndd.values["skip"]
    if not isinstance(skip, list) or any(type(code) is not int for code in skip):
        raise ConfigError("syndd.skip must list integer class codes")
    if syndd_labels.keys() & set(skip):
        raise ConfigError("syndd.labels and syndd.skip overlap")
    syndd_root = syndd.path("root", path.parent)
    dad_root = dad.path("root", path.parent)
    _check_output_root(out_root, (syndd_root, dad_root))
    return DataConfig(
        **settings,
        syndd_root=syndd_root,
        syndd_view=syndd.choice("view", "rear"),
        syndd_roi=_roi(syndd, "static"),
        syndd_labels=syndd_labels,
        skip=set(skip),
        dad_root=dad_root,
        dad_view=dad.choice("view", "front_IR"),
        dad_roi=_roi(dad, "full"),
        dad_labels=_labels(dad, str),
        dad_fps=dad.number("fps", positive=True),
        split_file=root.path("split_file", path.parent),
        face_roi=load_face_roi_params(syndd, "face_roi", path.parent)
        if roi_mode == "face_calibrated"
        else None,
        syndd_nir_weights=_nir_weights(syndd),
        dad_nir_weights=_nir_weights(dad),
    )


def _check_output_root(out_root: Path, sources: Iterable[Path]) -> None:
    for source_root in sources:
        if out_root.is_relative_to(source_root) or source_root.is_relative_to(out_root):
            raise ConfigError(f"out_root overlaps source directory {source_root}")


def assign_splits(path: Path, drivers: Iterable[str]) -> dict[str, str]:
    frozen = json.loads(path.read_text(encoding="utf-8"))
    assignment: dict[str, str] = {}
    for split in SPLITS:
        members = frozen.get(split) if isinstance(frozen, dict) else None
        if not isinstance(members, list) or any(not isinstance(item, str) for item in members):
            raise ValueError(f"{path}: expected a list of driver IDs for {split}")
        for driver in members:
            if driver in assignment and assignment[driver] != split:
                raise ValueError(f"Driver leakage: {driver} in {assignment[driver]} and {split}")
            if driver.startswith("dad_") and split != "test":
                raise ValueError(f"DAD is test-only: {driver} assigned to {split}")
            assignment[driver] = split
    drivers = set(drivers)
    if missing := drivers - assignment.keys():
        raise ValueError(f"Drivers missing from frozen split: {', '.join(sorted(missing))}")
    return {driver: assignment[driver] for driver in sorted(drivers)}


def sample_times(start: float, end: float, fps: float, trim: float = 0) -> Iterator[float]:
    """Return times on the recording's zero-anchored grid inside [start+trim, end-trim)."""
    for tick in range(ceil((start + trim) * fps - EPS), ceil((end - trim) * fps - EPS)):
        yield tick / fps


def covering_segment(segments: Iterable[Segment], t_s: float) -> Segment | None:
    """Prefer the shortest covering interval, then earliest start and stable row ID."""
    return min(
        (seg for seg in segments if seg.start_s <= t_s < seg.end_s),
        key=lambda seg: (seg.end_s - seg.start_s, seg.start_s, seg.segment_id),
        default=None,
    )


def write_csv(
    path: Path, fields: list[str], rows: Iterable[dict], *, durable: bool = False
) -> None:
    temp = path.with_suffix(path.suffix + ".tmp")
    with temp.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fields)
        writer.writeheader()
        writer.writerows(rows)
        if durable:
            stream.flush()
            os.fsync(stream.fileno())
    temp.replace(path)


def read_csv(path: Path) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8", newline="") as stream:
        yield from csv.DictReader(stream)


@dataclass(frozen=True)
class VideoJob:
    recording: Recording
    segments: tuple[Segment, ...]
    split: str
    kinds: tuple[str, ...]
    out_root: Path
    roi: RoiConfig
    sample_fps_train: float
    sample_fps_eval: float
    edge_trim_s: float
    jpeg_quality: int
    eof_tolerance_s: float = DEFAULT_EOF_TOLERANCE_S
    face_roi: FaceRoiParams | None = None
    nir_weights: Channels | None = None
    drop_fallback_videos: bool = False

    def directory(self, kind: str) -> Path:
        return self.out_root / kind / self.split / self.recording.driver_id / self.recording.stem


@dataclass
class TruncatedTail:
    dropped_timestamps: int
    seconds: float


@dataclass
class VideoResult:
    manifests: dict[str, Path]
    duration_s: float = 0
    error: str = ""
    truncated_tail: TruncatedTail | None = None
    calibration: dict | None = None


def frame_requests(
    job: VideoJob, kind: str, count: int, native_fps: float
) -> Iterator[tuple[int, Segment | None]]:
    """Choose native frames at or after grid ticks, without duplicating a frame."""
    train = kind == "frames" and job.split == "train"
    rate = job.sample_fps_train if train else job.sample_fps_eval
    trim = job.edge_trim_s if train else 0
    previous = -1
    for t_s in sample_times(0, count / native_fps, min(rate, native_fps)):
        index = ceil(t_s * native_fps - EPS)
        if index == previous or index >= count:
            continue
        previous = index
        actual = index / native_fps
        segment = covering_segment(job.segments, actual)
        if kind == "streams" or (
            segment
            and segment.label != "SKIP"
            and segment.start_s + trim <= actual < segment.end_s - trim
        ):
            yield index, segment


def _frame_row(job: VideoJob, image_path: Path, t_s: float, segment: Segment | None) -> dict:
    recording = job.recording
    return {
        "path": image_path.relative_to(job.out_root).as_posix(),
        "source": recording.source,
        "driver": recording.driver_id,
        "split": job.split,
        "video": str(recording.path),
        "segment_id": segment.segment_id if segment else "",
        "t_s": f"{t_s:.9f}",
        "label": segment.label if segment else "UNLABELLED",
        "source_label": segment.source_label if segment else "",
        "modality": recording.modality,
    }


def _extract(
    job: VideoJob, rows: dict[str, list[dict]]
) -> tuple[float, float, dict[str, list[int]]]:
    recording = job.recording
    cap = None
    try:
        images = dict(recording.images)
        if images:
            count, fps = recording.images[-1][0] + 1, recording.fps
        else:
            cap = cv2.VideoCapture(str(recording.path))
            if not cap.isOpened():
                raise OSError("cannot open video")
            fps = cap.get(cv2.CAP_PROP_FPS)
            if not isfinite(fps) or fps <= 0:
                fps = recording.fps
            frame_count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            if not isfinite(frame_count) or frame_count < 1 or not isfinite(fps) or fps <= 0:
                raise OSError("invalid video frame count or FPS")
            count = int(frame_count)

        requests = {kind: dict(frame_requests(job, kind, count, fps)) for kind in rows}
        for index in range(count):
            if cap is not None and not cap.grab():
                dropped = {
                    kind: [requested for requested in times if requested >= index]
                    for kind, times in requests.items()
                }
                return index / fps, (count - index) / fps, dropped
            targets = [kind for kind, times in requests.items() if index in times]
            if not targets:
                continue
            if cap is None:
                if index not in images:
                    continue
                frame = cv2.imread(str(images[index]), cv2.IMREAD_GRAYSCALE)
            else:
                _, frame = cap.retrieve()
            if frame is None or not frame.size:
                raise OSError(f"unable to decode frame {index}")
            gray = (
                to_gray(frame)
                if job.nir_weights is None
                else rgb_to_nir_gray(frame, job.nir_weights)
            )
            box = compute_roi(gray.shape, job.roi)
            crop = crop_and_resize(gray, box, 224, letterbox=job.roi.mode == "full")
            t_s = index / fps
            for kind in targets:
                path = job.directory(kind) / f"{round(t_s * 1000):010d}.jpg"
                if not cv2.imwrite(str(path), crop, [cv2.IMWRITE_JPEG_QUALITY, job.jpeg_quality]):
                    raise OSError(f"unable to write {path}")
                rows[kind].append(_frame_row(job, path, t_s, requests[kind][index]))
        return count / fps, 0.0, {}
    finally:
        if cap is not None:
            cap.release()


def _fingerprint(job: VideoJob, kind: str) -> str:
    # Include media identity, annotations and all settings affecting the cached rows.
    recording = job.recording
    stat = recording.path.stat()
    values = (
        2,
        recording.path,
        stat.st_size,
        stat.st_mtime_ns,
        recording.fps,
        recording.images,
        job.segments,
        job.split,
        kind,
        job.roi,
        job.sample_fps_train,
        job.sample_fps_eval,
        job.edge_trim_s,
        job.jpeg_quality,
        job.eof_tolerance_s,
    )
    if job.nir_weights is not None:
        values += (job.nir_weights,)
    return hashlib.sha256(repr(values).encode()).hexdigest()


def calibrate_video(job: VideoJob, params: FaceRoiParams) -> tuple[VideoJob, dict]:
    with closing(sample_video(job.recording.path, params.sample_frames)) as frames:
        result = calibrate_face_roi(frames, params)
    if result.box_norm is not None:
        job = replace(job, roi=replace(job.roi, box=result.box_norm, margin=0, square=True))
    side = None
    if result.frame_hw is not None:
        x0, y0, x1, y1 = compute_roi(result.frame_hw, job.roi)
        width, height = x1 - x0, y1 - y0
        side = min(width, height) if job.roi.square else max(width, height)
    row = {
        "video": str(job.recording.path),
        "driver": job.recording.driver_id,
        "ok": result.ok,
        "reason": result.reason,
        "n_detections": result.n_detections,
        "box": json.dumps(job.roi.box),
        "face_h_px": result.median_face[3] if result.median_face is not None else None,
        "crop_side_px": side,
        "fallback_used": not result.ok,
        "dropped": job.drop_fallback_videos and not result.ok,
    }
    return job, row


def extract_video(job: VideoJob) -> VideoResult:
    calibration = None
    if job.face_roi is not None:
        cv2.setNumThreads(1)
        job, calibration = calibrate_video(job, job.face_roi)
        if calibration["dropped"]:
            return VideoResult({}, calibration=calibration)
    manifests = {}
    pending = []
    duration = 0.0
    shortfall = 0.0
    dropped_indices: set[int] = set()
    error = ""
    try:
        for kind in job.kinds:
            folder = job.directory(kind)
            marker, manifest = folder / "_done.json", folder / "_frames.csv"
            fingerprint = _fingerprint(job, kind)
            if marker.is_file() and manifest.is_file():
                try:
                    cached = json.loads(marker.read_text(encoding="utf-8"))
                    if cached["fingerprint"] == fingerprint:
                        cached_duration = float(cached["duration_s"])
                        cached_shortfall = float(cached["shortfall_s"])
                        dropped_indices.update(cached["dropped_indices"])
                        duration = cached_duration
                        shortfall = max(shortfall, cached_shortfall)
                        manifests[kind] = manifest
                        continue
                except (ValueError, KeyError, TypeError):
                    pass
            folder.mkdir(parents=True, exist_ok=True)
            marker.unlink(missing_ok=True)
            pending.append((kind, marker, manifest, fingerprint))

        if pending:
            cv2.setNumThreads(1)
            rows: dict[str, list[dict]] = {kind: [] for kind, *_ in pending}
            duration, decoded_shortfall, dropped = _extract(job, rows)
            shortfall = max(shortfall, decoded_shortfall)
            dropped_indices.update(index for indices in dropped.values() for index in indices)
            for kind, _, manifest, _ in pending:
                write_csv(manifest, FRAME_FIELDS, rows[kind], durable=True)
                manifests[kind] = manifest
        if shortfall > job.eof_tolerance_s:
            error = f"EOF shortfall {shortfall:.3f}s exceeds {job.eof_tolerance_s:.3f}s tolerance"
        elif pending:
            for kind, marker, _, fingerprint in pending:
                temp = marker.with_suffix(".tmp")
                temp.write_text(
                    json.dumps(
                        {
                            "fingerprint": fingerprint,
                            "duration_s": duration,
                            "shortfall_s": shortfall,
                            "dropped_indices": dropped.get(kind, []),
                        }
                    ),
                    encoding="utf-8",
                )
                temp.replace(marker)
    except (OSError, cv2.error, ValueError) as exc:
        error = str(exc)
    tail = TruncatedTail(len(dropped_indices), shortfall) if shortfall else None
    return VideoResult(manifests, duration, error, tail, calibration)


def segment_rows(segments: Iterable[Segment], assignments: dict[str, str]) -> Iterator[dict]:
    for seg in segments:
        yield {
            "source": seg.source,
            "kind": seg.kind,
            "driver": seg.driver_id,
            "split": assignments[seg.driver_id],
            "video": str(seg.video_path),
            "segment_id": seg.segment_id,
            "start_s": seg.start_s,
            "end_s": seg.end_s,
            "label": seg.label,
            "source_label": seg.source_label,
        }


def _clip_segments(
    segments: list[Segment], durations: dict[Path, float]
) -> tuple[list[Segment], list[str]]:
    clipped = []
    warnings = []
    for seg in segments:
        duration = durations.get(seg.video_path, seg.end_s)
        if seg.end_s > duration:
            action = "clipped" if seg.start_s < duration else "omitted"
            warnings.append(
                f"{seg.video_path} ({seg.segment_id}): annotation ends at {seg.end_s:.3f}s, "
                f"recording ends at {duration:.3f}s ({action})"
            )
            if action == "omitted":
                continue
            seg = replace(seg, end_s=duration)
        clipped.append(seg)
    return clipped, warnings


@dataclass
class Counts:
    segments: int = 0
    segment_seconds: float = 0
    frames: int = 0
    frame_seconds: float = 0
    stream_frames: int = 0
    stream_seconds: float = 0


def write_stats(
    cfg: ExtractionConfig,
    assignments: dict[str, str],
    segments: list[Segment],
    manifests: dict[tuple[str, str], list[Path]],
    hours: dict[str, float],
    inventories: tuple[Inventory, ...],
    failures: dict[str, str],
    warnings: list[str],
    truncated_tails: dict[str, TruncatedTail],
    scope: dict,
    calibration: list[dict] | None = None,
) -> Path:
    classes = (*CLASSES, "UNLABELLED")
    if isinstance(cfg, (EatSenseConfig, DriveActConfig, DnaMirrorConfig)):
        classes = (*CLASSES, "SKIP", "UNLABELLED")
    per_split = {split: {label: Counts() for label in classes} for split in SPLITS}
    per_driver = {driver: {label: Counts() for label in classes} for driver in assignments}
    for seg in segments:
        for group in (per_split[assignments[seg.driver_id]], per_driver[seg.driver_id]):
            count = group[seg.label]
            count.segments += 1
            count.segment_seconds += seg.end_s - seg.start_s
    for (kind, split), paths in manifests.items():
        fps = cfg.sample_fps_train if split == "train" else cfg.sample_fps_eval
        for path in paths:
            for row in read_csv(path):
                for group in (per_split[split], per_driver[row["driver"]]):
                    count = group[row["label"]]
                    if kind == "frames":
                        count.frames += 1
                        count.frame_seconds += 1 / fps
                    else:
                        count.stream_frames += 1
                        count.stream_seconds += 1 / fps

    def imbalance(values: dict[str, Counts], attr: str) -> float | None:
        nonzero = [
            getattr(values[label], attr) for label in CLASSES if getattr(values[label], attr)
        ]
        return max(nonzero) / min(nonzero) if len(nonzero) > 1 else None

    ratios = {
        split: {
            field: imbalance(counts, field) for field in ("frames", "segments", "stream_frames")
        }
        for split, counts in per_split.items()
    }
    stats = {
        "scope": scope,
        "driver_counts": {split: sum(s == split for s in assignments.values()) for split in SPLITS},
        "unknown_labels": 0,
        "driver_splits_disjoint": True,
        "by_split": {
            split: {k: asdict(v) for k, v in counts.items()} for split, counts in per_split.items()
        },
        "by_driver": {
            driver: {
                "split": assignments[driver],
                "classes": {k: asdict(v) for k, v in counts.items()},
            }
            for driver, counts in per_driver.items()
        },
        "imbalance_ratio": ratios,
        "skipped_rows": dict(sum((inv.skipped for inv in inventories), start=Inventory().skipped)),
        "unmatched_annotation_rows": [row for inv in inventories for row in inv.unmatched],
        "missing_videos": sorted(set().union(*(inv.missing for inv in inventories))),
        "missing_image_indices": {
            path: count for inv in inventories for path, count in inv.missing_frames.items()
        },
        "corrupt_videos": failures,
        "truncated_tail": [
            {"video": video, **asdict(tail)} for video, tail in truncated_tails.items()
        ],
        "annotation_warnings": warnings,
        "eval_stream_hours": hours,
    }
    lines = [
        "# Eating dataset statistics",
        "",
        f"Run scope: {scope}",
        "",
        "Split groups are disjoint. Unknown labels: 0.",
        "",
        "## Counts by split and class",
        "",
        "Frame and stream seconds are sample counts divided by the configured rate.",
        "",
        "| Split | Class | Segments | Labelled s | Frames | Frame s | Stream frames | Stream s |",
        "| --- | --- | ---: | ---: | ---: | ---: | ---: | ---: |",
    ]
    for split, counts in per_split.items():
        for label, c in counts.items():
            lines.append(
                f"| {split} | {label} | {c.segments} | {c.segment_seconds:.3f} | {c.frames} | "
                f"{c.frame_seconds:.3f} | {c.stream_frames} | {c.stream_seconds:.3f} |"
            )
    lines += [
        "",
        "## Drivers",
        "",
        "| Driver | Split | Segments | Labelled s | Frames | Stream frames |",
        "| --- | --- | ---: | ---: | ---: | ---: |",
    ]
    for driver, counts in per_driver.items():
        total = [
            sum(getattr(c, field) for c in counts.values())
            for field in ("segments", "segment_seconds", "frames", "stream_frames")
        ]
        lines.append(
            f"| {driver} | {assignments[driver]} | {total[0]} | {total[1]:.3f} | {total[2]} | {total[3]} |"
        )
    lines += ["", "## Imbalance ratios (largest / smallest present class)", ""]
    lines.extend(f"- {split}: {values}" for split, values in ratios.items())
    lines += ["", "## Whole eval-stream hours", ""]
    lines.extend(f"- {split}: {value:.6f}" for split, value in hours.items())
    for title, values in (
        ("Skipped rows by reason", [f"{k}: {v}" for k, v in stats["skipped_rows"].items()]),
        ("Unmatched annotation rows", stats["unmatched_annotation_rows"]),
        ("Missing videos or clips", stats["missing_videos"]),
        (
            "Clips with missing image indices",
            [f"{path}: {count}" for path, count in stats["missing_image_indices"].items()],
        ),
        ("Corrupt videos or extraction failures", [f"{k}: {v}" for k, v in failures.items()]),
        (
            "Truncated tails",
            [
                f"{video}: {tail.dropped_timestamps} dropped timestamps, {tail.seconds:.3f}s"
                for video, tail in truncated_tails.items()
            ],
        ),
        ("Annotations extending beyond media", warnings),
    ):
        lines.extend(("", f"## {title} ({len(values)})", ""))
        lines.extend(f"- {value}" for value in values)
    if calibration is not None:
        fallbacks = sum(row["fallback_used"] for row in calibration)
        dropped = {row["video"]: FALLBACK_DROP_REASON for row in calibration if row["dropped"]}
        crop_sides = {}
        stats["roi_calibration"] = {
            "recordings": len(calibration),
            "static_fallbacks": fallbacks,
            "dropped_videos": dropped,
            "crop_side_px": crop_sides,
        }
        lines += [
            "",
            "## Face ROI calibration",
            "",
            f"Static fallbacks: {fallbacks}/{len(calibration)}",
        ]
        lines.extend(f"- {video}: {reason}" for video, reason in dropped.items())
        for fallback, label in ((False, "Calibrated"), (True, "Fallback")):
            sides = [
                row["crop_side_px"]
                for row in calibration
                if row["fallback_used"] == fallback and row["crop_side_px"] is not None
            ]
            if sides:
                low, middle, high = min(sides), median(sides), max(sides)
                crop_sides[label.lower()] = {
                    "count": len(sides),
                    "min": low,
                    "median": middle,
                    "max": high,
                }
                lines.append(
                    f"- {label} crop side (px), min / median / max (n={len(sides)}): "
                    f"{low} / {middle:g} / {high}"
                )
    (cfg.out_root / "stats.json").write_text(json.dumps(stats, indent=2) + "\n", encoding="utf-8")
    path = cfg.out_root / "stats.md"
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return path


def prepare(
    cfg: DataConfig | EatSenseConfig | EbddConfig | DriveActConfig | DnaMirrorConfig,
    logger: logging.Logger,
    only: str = "all",
    drivers: set[str] | None = None,
    limit_videos: int | None = None,
    dry_run: bool = False,
) -> Path:
    cfg.out_root.mkdir(parents=True, exist_ok=True)
    if isinstance(cfg, EatSenseConfig):
        inventories = (
            eatsense_segments(
                cfg.labels_dir, cfg.videos_dir, cfg.mapping, approach_window_s=cfg.approach_window_s
            ),
            eatsense_segments(
                cfg.test_labels_dir,
                cfg.test_videos_dir,
                cfg.mapping,
                approach_window_s=cfg.approach_window_s,
            ),
        )
        if missing := sorted(set().union(*(inv.missing for inv in inventories))):
            raise FileNotFoundError("\n".join(missing))
        assignments = eatsense_split(*inventories, seed=cfg.seed, val_fraction=cfg.val_fraction)
        recordings = [rec for inv in inventories for rec in inv.recordings]
        split_report = {
            "seed": cfg.seed,
            "val_fraction": cfg.val_fraction,
            "date_groups": assignments,
            "videos": {
                rec.stem: {"split": assignments[rec.driver_id], "fps": rec.fps}
                for rec in recordings
            },
        }
        (cfg.out_root / "eatsense_split.json").write_text(
            json.dumps(split_report, indent=2) + "\n", encoding="utf-8"
        )
        roi_settings = {"eatsense": (cfg.roi, cfg.face_roi, cfg.nir_weights)}
    elif isinstance(cfg, DriveActConfig):
        inventory = driveandact_segments(cfg.annotations_csv, cfg.videos_dir, cfg.mapping)
        inventories = (inventory,)
        if inventory.missing:
            raise FileNotFoundError("\n".join(sorted(inventory.missing)))
        recordings = inventory.recordings
        assignments = driveandact_split(cfg.split_dir)
        if unassigned := {rec.driver_id for rec in recordings} - assignments.keys():
            raise ValueError(f"Drive&Act participants missing from split 0: {sorted(unassigned)}")
        split_report = {
            "participant_groups": assignments,
            "videos": {
                rec.stem: {"split": assignments[rec.driver_id], "fps": rec.fps}
                for rec in recordings
            },
        }
        (cfg.out_root / "driveandact_split.json").write_text(
            json.dumps(split_report, indent=2) + "\n", encoding="utf-8"
        )
        roi_settings = {"driveandact": (cfg.roi, cfg.face_roi, cfg.nir_weights)}
    elif isinstance(cfg, DnaMirrorConfig):
        inventory, assignments = dna_mirror_clips(
            cfg.clips_root,
            cfg.mapping,
            val_fraction=cfg.val_fraction,
            seed=cfg.seed,
            split_file=cfg.split_file,
        )
        inventories = (inventory,)
        recordings = inventory.recordings
        split_report = {
            "clip_groups": assignments,
            "videos": {
                rec.stem: {"split": assignments[rec.driver_id], "fps": rec.fps}
                for rec in recordings
            },
        }
        if cfg.split_file is None:
            split_report.update(seed=cfg.seed, val_fraction=cfg.val_fraction)
        else:
            split_report["split_file"] = str(cfg.split_file)
        (cfg.out_root / "dna_mirror_split.json").write_text(
            json.dumps(split_report, indent=2) + "\n", encoding="utf-8"
        )
        roi_settings = {"dna_mirror": (cfg.roi, None, cfg.nir_weights)}
    elif isinstance(cfg, EbddConfig):
        inventory = ebdd_recordings(cfg.root, cfg.labels)
        inventories = (inventory,)
        recordings = inventory.recordings
        assignments = ebdd_split((rec.driver_id for rec in recordings), seed=cfg.seed)
        roi_settings = {"ebdd": (cfg.roi, cfg.face_roi, cfg.nir_weights)}
    else:
        inventories = (
            syndd_segments(cfg.syndd_root, cfg.syndd_labels, cfg.skip, cfg.syndd_view),
            dad_clips(cfg.dad_root, cfg.dad_labels, cfg.dad_fps, cfg.dad_view),
        )
        recordings = [rec for inv in inventories for rec in inv.recordings]
        assignments = assign_splits(cfg.split_file, (rec.driver_id for rec in recordings))
        roi_settings = {
            "syndd": (cfg.syndd_roi, cfg.face_roi, cfg.syndd_nir_weights),
            "dad": (cfg.dad_roi, None, cfg.dad_nir_weights),
        }
    logger.info("Split groups are disjoint; found zero unknown labels.")
    if drivers is not None:
        if unknown := drivers - assignments.keys():
            raise ValueError(
                f"Unknown or unavailable driver selection: {', '.join(sorted(unknown))}"
            )
        recordings = [rec for rec in recordings if rec.driver_id in drivers]
    if limit_videos is not None:
        recordings = recordings[:limit_videos]
    assignments = {rec.driver_id: assignments[rec.driver_id] for rec in recordings}
    paths = {rec.path for rec in recordings}
    grouped: dict[Path, list[Segment]] = defaultdict(list)
    segments = []
    for inv in inventories:
        for seg in inv.segments:
            if seg.video_path in paths:
                grouped[seg.video_path].append(seg)
                segments.append(seg)
    outputs = (
        ()
        if dry_run or only == "segments"
        else (MANIFESTS["train"] + MANIFESTS["eval"] if only == "all" else MANIFESTS[only])
    )
    manifests: dict[tuple[str, str], list[Path]] = {output: [] for output in outputs}
    if isinstance(cfg, EbddConfig) and outputs:
        # Refresh empty frame manifests too, so eval-only runs cannot expose stale training rows.
        manifests.setdefault(("frames", "val"), [])
        if not cfg.use_for_train:
            manifests.setdefault(("frames", "train"), [])
    jobs = []
    for rec in recordings:
        split = assignments[rec.driver_id]
        kinds = tuple(
            kind
            for kind, target in outputs
            if split == target
            and (
                not isinstance(cfg, EbddConfig)
                or kind == "streams"
                or (split == "train" and cfg.use_for_train)
            )
        )
        if kinds:
            roi, face_roi, nir_weights = roi_settings[rec.source]
            jobs.append(
                VideoJob(
                    rec,
                    tuple(grouped[rec.path]),
                    split,
                    kinds,
                    cfg.out_root,
                    roi,
                    cfg.sample_fps_train,
                    cfg.sample_fps_eval,
                    cfg.edge_trim_s,
                    cfg.jpeg_quality,
                    cfg.eof_tolerance_s,
                    face_roi,
                    nir_weights,
                    drop_fallback_videos=isinstance(cfg, (EatSenseConfig, DriveActConfig))
                    and cfg.drop_fallback_videos,
                )
            )

    hours = {"val": 0.0, "test": 0.0}
    failures = {}
    durations = {}
    truncated_tails = {}
    calibrations = []
    dropped_videos = set()
    with ExitStack() as stack:
        results = map(extract_video, jobs)
        if jobs and cfg.workers > 1:
            pool = stack.enter_context(Pool(min(cfg.workers, len(jobs))))
            results = pool.imap(extract_video, jobs)
        for job, result in zip(jobs, results, strict=True):
            video = job.recording.path
            if result.calibration is not None:
                calibrations.append(result.calibration)
                if result.calibration["dropped"]:
                    dropped_videos.add(video)
                    logger.warning("%s: %s", video, FALLBACK_DROP_REASON)
                    continue
            for kind, manifest in result.manifests.items():
                manifests[kind, job.split].append(manifest)
            if result.manifests:
                durations[video] = result.duration_s
            if "streams" in result.manifests:
                hours[job.split] += result.duration_s / 3600
            if tail := result.truncated_tail:
                truncated_tails[str(video)] = tail
                logger.warning(
                    "%s: truncated_tail, %d dropped timestamps, %.3fs",
                    video,
                    tail.dropped_timestamps,
                    tail.seconds,
                )
            if result.error:
                logger.warning("%s: %s", video, result.error)
                failures[str(video)] = result.error
            else:
                logger.info("Ready %s (%s)", video, ", ".join(result.manifests))
    report_roi = cfg.face_roi is not None and bool(outputs)
    if report_roi:
        write_csv(cfg.out_root / "roi_calibration.csv", ROI_FIELDS, calibrations)
    segments, warnings = _clip_segments(
        [seg for seg in segments if seg.video_path not in dropped_videos], durations
    )
    if not dry_run:
        scoring_segments = segments
        if isinstance(cfg, (EatSenseConfig, DriveActConfig)):
            scoring_segments = segments + eatsense_events(segments, cfg.merge_gap_s)
        write_csv(
            cfg.out_root / "segments.csv",
            SEGMENT_FIELDS,
            segment_rows(scoring_segments, assignments),
        )
    for (kind, split), part_paths in manifests.items():
        write_csv(
            cfg.out_root / f"{kind}_{split}.csv",
            FRAME_FIELDS,
            (row for part in part_paths for row in read_csv(part)),
        )
    scope = {
        "only": only,
        "dry_run": dry_run,
        "drivers": sorted(drivers) if drivers else None,
        "limit_videos": limit_videos,
        "recordings": len(recordings),
    }
    path = write_stats(
        cfg,
        assignments,
        segments,
        manifests,
        hours,
        inventories,
        failures,
        warnings,
        truncated_tails,
        scope,
        calibrations if report_roi else None,
    )
    logger.info(
        "%d recordings selected, %d labelled segments, %d unmatched annotation entries, "
        "%d extraction failures",
        len(recordings),
        len(segments),
        sum(len(inv.unmatched) for inv in inventories),
        len(failures),
    )
    return path
