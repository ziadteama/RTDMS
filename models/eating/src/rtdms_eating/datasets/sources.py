"""Read SynDD, DAD, EatSense, EBDD and Drive&Act annotations and media inventories."""

import csv
import logging
import re
from collections import Counter, defaultdict
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field, replace
from itertools import groupby
from math import isfinite
from pathlib import Path
from random import Random

import cv2

CLASSES = ("NORMAL", "EATING", "DRINKING")
EBDD_TEST_DRIVERS = frozenset({"AKKAS", "EHSAN", "RIPON", "TASHRIF"})
EBDD_LABELS = ("ATTENTIVE", "CELL_PHONE", "PHONE", "EATING", "TEXT", "UNATTENTIVE")


@dataclass(frozen=True)
class Segment:
    source: str
    driver_id: str
    video_path: Path
    start_s: float
    end_s: float
    source_label: str
    label: str
    segment_id: str
    modality: str
    kind: str = "segment"


@dataclass(frozen=True)
class Recording:
    source: str
    driver_id: str
    path: Path
    modality: str
    images: tuple[tuple[int, Path], ...] = ()
    fps: float = 0
    stem_override: str = ""

    @property
    def stem(self) -> str:
        if self.stem_override:
            return self.stem_override
        if self.source == "driveandact":
            return f"{self.path.parent.name}_{self.path.stem.removesuffix('.kinect_color')}"
        if self.source == "eatsense":
            match = EATSENSE_VIDEO.fullmatch(self.path.name)
            if match:
                return match[1] or match[2]
        # Every DAD clip directory has the same view name.
        return self.path.parent.name if self.source == "dad" else self.path.stem


@dataclass
class Inventory:
    recordings: list[Recording] = field(default_factory=list)
    segments: list[Segment] = field(default_factory=list)
    skipped: Counter[str] = field(default_factory=Counter)
    unmatched: list[str] = field(default_factory=list)
    missing: set[str] = field(default_factory=set)
    missing_frames: dict[str, int] = field(default_factory=dict)


# View normalization, block matching and forward-fill adapted from rtdms_distraction.datasets.syndd.
def _view(name: str) -> str:
    name = re.sub(r"[^a-z]", "", name.lower())
    return next((view for view in ("rear", "dash", "right") if name.startswith(view)), "")


def _block(name: str) -> int | None:
    match = re.search(r"\d+.*?_(\d+)$", Path(name).stem)
    return int(match[1]) if match else None


def _seconds(value: str) -> float:
    if not re.fullmatch(r"\d+:[0-5]\d:[0-5]\d(?:\.\d+)?", value):
        raise ValueError(f"invalid timestamp {value!r}")
    hours, minutes, seconds = map(float, value.split(":"))
    return hours * 3600 + minutes * 60 + seconds


def _annotation_rows(path: Path) -> list[tuple[int, str, str, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        required = {"Filename", "Camera View", "Start Time", "End Time", "Label (Primary)"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(
                f"{path}: missing columns {sorted(required - set(reader.fieldnames or ()))}"
            )
        rows = []
        filename = view = ""
        for row in reader:
            new_file = (row["Filename"] or "").strip()
            if new_file and new_file != filename:
                view = ""
            filename = new_file or filename
            view = _view(row["Camera View"] or "") or view or _view(filename)
            rows.append((reader.line_num, filename, view, row))
        return rows


def syndd_segments(
    root: Path, labels: dict[int, str], skip: set[int], view: str = "rear"
) -> Inventory:
    inventory = Inventory()
    folders = sorted(path for path in root.glob("user_id_*") if path.is_dir())
    if not folders:
        raise FileNotFoundError(f"SynDD: no driver directories in {root}")
    unknown = []
    for folder in folders:
        driver = f"syndd_{folder.name.removeprefix('user_id_')}"
        csv_path = folder / f"{folder.name}.csv"
        videos = {}
        for path in sorted(folder.iterdir()):
            if not path.is_file() or path.suffix.lower() != ".mp4" or _view(path.stem) != view:
                continue
            block = _block(path.name)
            if block is None or block in videos:
                raise ValueError(f"{path}: invalid or duplicate SynDD recording block")
            videos[block] = path
            inventory.recordings.append(Recording("syndd", driver, path, "mono_daylight"))
        if not csv_path.is_file():
            inventory.unmatched.append(f"{csv_path}: missing annotation CSV")
            continue
        rows = _annotation_rows(csv_path)
        primary_blocks = {_block(name) for _, name, kind, _ in rows if kind == view}
        for line, name, kind, row in rows:
            block = _block(name)
            context = f"{csv_path}:{line} ({name})"
            source_label = (row["Label (Primary)"] or "").strip()
            match = re.fullmatch(r"Class\s+(\d+)", source_label, flags=re.IGNORECASE)
            code = int(match[1]) if match else None
            if code not in labels and code not in skip:
                unknown.append(f"{context}: {source_label!r}")
                continue
            if not kind:
                inventory.skipped["unknown_camera_view"] += 1
                inventory.unmatched.append(f"{context}: could not identify camera view")
                continue
            if kind != view and (kind != "dash" or block in primary_blocks):
                inventory.skipped["other_camera_view"] += 1
                continue
            video = videos.get(block)
            if video is None:
                inventory.unmatched.append(context)
                inventory.missing.add(f"{folder}: {view} recording block {block}")
            if code in skip:
                inventory.skipped["configured_class_skip"] += 1
                continue
            try:
                start = _seconds((row["Start Time"] or "").strip())
                end = _seconds((row["End Time"] or "").strip())
                if end <= start:
                    raise ValueError("nonpositive interval")
            except ValueError as exc:
                inventory.skipped["invalid_interval"] += 1
                inventory.unmatched.append(f"{context}: {exc}")
                continue
            if video is not None:
                inventory.segments.append(
                    Segment(
                        "syndd",
                        driver,
                        video,
                        start,
                        end,
                        source_label,
                        labels[code],
                        f"{driver}:{line}",
                        "mono_daylight",
                    )
                )
    if unknown:
        raise ValueError("Unknown SynDD labels:\n" + "\n".join(unknown))
    return inventory


def dad_clips(root: Path, labels: dict[str, str], fps: float, view: str = "front_IR") -> Inventory:
    inventory = Inventory()
    testers = sorted(path for path in root.glob("Tester*") if path.is_dir())
    if not testers:
        raise FileNotFoundError(f"DAD: no Tester directories in {root}")
    unknown = []
    for tester in testers:
        driver = f"dad_{tester.name}"
        for activity in sorted(path for path in tester.iterdir() if path.is_dir()):
            name = activity.name
            if name not in labels:
                unknown.append(str(activity))
                continue
            clip = activity / view
            frames = []
            if clip.is_dir():
                for path in clip.iterdir():
                    if path.is_file() and (match := re.fullmatch(r"img_(\d+)\.png", path.name)):
                        frames.append((int(match[1]), path))
            if not frames:
                inventory.missing.add(f"{clip}: no numbered PNG frames")
                continue
            frames.sort()
            if len({number for number, _ in frames}) != len(frames):
                inventory.missing.add(f"{clip}: duplicate image numbers")
                continue
            count = frames[-1][0] + 1
            if count > len(frames):
                inventory.missing_frames[str(clip)] = count - len(frames)
            images = tuple(frames)
            inventory.recordings.append(Recording("dad", driver, clip, "ir", images, fps))
            inventory.segments.append(
                Segment(
                    "dad",
                    driver,
                    clip,
                    0.0,
                    count / fps,
                    name,
                    labels[name],
                    f"{driver}:{name}",
                    "ir",
                )
            )
    if unknown:
        raise ValueError("Unknown DAD folders:\n" + "\n".join(unknown))
    return inventory


EATSENSE_ID = r"\d{8}_\d{6}"
EATSENSE_APPROACH = "move hand towards mouth"
DEFAULT_APPROACH_WINDOW_S = 2.0
EATSENSE_VIDEO = re.compile(
    rf"(?:({EATSENSE_ID})|out_rgb_\[({EATSENSE_ID})\])_anonymized\.mp4", re.IGNORECASE
)


def parse_ebdd_filename(path: Path) -> tuple[str, str]:
    driver, _, label = path.stem.upper().partition("_")
    if not driver or label not in EBDD_LABELS:
        raise ValueError(f"{path}: unknown EBDD label suffix or missing driver")
    return driver, label


def ebdd_recordings(root: Path, labels: dict[str, str] | None = None) -> Inventory:
    """Read a single whole-video annotation per recording from its filename."""
    if labels is None:
        labels = {label: "EATING" if label == "EATING" else "NORMAL" for label in EBDD_LABELS}
    videos = sorted(
        path for path in root.rglob("*") if path.suffix.lower() == ".mp4" and path.is_file()
    )
    if not videos:
        raise FileNotFoundError(f"EBDD: no MP4s in {root}")
    inventory = Inventory()
    seen = set()
    for video in videos:
        driver, source_label = parse_ebdd_filename(video)
        if (driver, source_label) in seen:
            raise ValueError(f"{video}: duplicate EBDD driver and label")
        seen.add((driver, source_label))
        cap = cv2.VideoCapture(str(video))
        try:
            fps = cap.get(cv2.CAP_PROP_FPS)
            count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
            if not cap.isOpened() or not (
                isfinite(fps) and fps > 0 and isfinite(count) and count >= 1
            ):
                raise OSError(f"{video}: cannot read EBDD video duration")
        finally:
            cap.release()
        modality = "rgb_nir_style"
        inventory.recordings.append(Recording("ebdd", driver, video, modality, fps=fps))
        inventory.segments.append(
            Segment(
                "ebdd",
                driver,
                video,
                0.0,
                int(count) / fps,
                source_label,
                labels[source_label],
                f"ebdd:{driver}:{source_label}",
                modality,
            )
        )
    return inventory


def ebdd_split(drivers: Iterable[str], seed: int = 42) -> dict[str, str]:
    """Preserve the historical test drivers and sample validation from the rest."""
    drivers = set(drivers)
    if missing := EBDD_TEST_DRIVERS - drivers:
        raise ValueError(f"EBDD: missing held-out test drivers {sorted(missing)}")
    development = sorted(drivers - EBDD_TEST_DRIVERS)
    if len(development) < 3:
        raise ValueError("EBDD requires at least three non-test drivers")
    validation = set(Random(seed).sample(development, 2))
    return {
        driver: "test"
        if driver in EBDD_TEST_DRIVERS
        else "val"
        if driver in validation
        else "train"
        for driver in sorted(drivers)
    }


def _video_fps(video: Path, fallback: float) -> float:
    cap = cv2.VideoCapture(str(video))
    try:
        fps = cap.get(cv2.CAP_PROP_FPS)
        return fps if isfinite(fps) and fps > 0 else fallback
    finally:
        cap.release()


def _video_frame_count(video: Path) -> int:
    cap = cv2.VideoCapture(str(video))
    try:
        count = cap.get(cv2.CAP_PROP_FRAME_COUNT)
        if not isfinite(count) or count < 1:
            raise ValueError(f"{video}: invalid frame count {count}")
        return int(count)
    finally:
        cap.release()


def dna_mirror_clips(
    clips_root: Path,
    mapping: dict[str, str],
    view: str = "inner_mirror",
    val_fraction: float = 0.15,
    seed: int = 42,
    split_file: Path | None = None,
) -> tuple[Inventory, dict[str, str]]:
    """Import whole clips with a driver split or a stratified development split."""
    split_rows: dict[tuple[str, str], tuple[str, list[str]]] = {}
    if split_file is not None:
        logging.getLogger(__name__).info(
            "Ignoring val_fraction for mirror split file %s", split_file
        )
        with split_file.open(newline="", encoding="utf-8-sig") as file:
            for row in csv.DictReader(file):
                key = (row["activity"], row["file"])
                if key in split_rows or row["split"] not in ("train", "val", "drop"):
                    raise ValueError(f"{split_file}: duplicate clip or invalid split for {key}")
                participants = row["possible"].split(";") if row["possible"] else []
                split_rows[key] = (row["split"], participants)
    elif not 0 <= val_fraction < 1:
        raise ValueError("val_fraction must be in [0, 1)")
    inventory = Inventory()
    assignments: dict[str, str] = {}
    by_label: dict[str, list[str]] = defaultdict(list)
    clips = []
    for split in ("train", "test"):
        for folder in sorted((clips_root / split).iterdir()):
            if not folder.is_dir():
                continue
            activity = folder.name
            if activity not in mapping:
                raise ValueError(f"{folder}: Unknown Drive&Act activity {activity!r}")
            slug = re.sub(r"[^a-z0-9]+", "_", activity.lower()).strip("_")
            for video in sorted(folder.iterdir()):
                if (
                    video.is_file()
                    and video.suffix.lower() == ".mp4"
                    and video.name.startswith(view)
                ):
                    clips.append((split, activity, video, f"{slug}_{video.stem}"))

    stems = Counter(stem.casefold() for _, _, _, stem in clips)
    used_stems = set(stems)
    for split, activity, video, stem in clips:
        assigned_split = split
        participants = []
        if split == "train" and split_file is not None:
            key = (activity, video.name)
            if key not in split_rows:
                raise ValueError(f"{split_file}: missing split for {video}")
            assigned_split, participants = split_rows[key]
            if assigned_split == "drop":
                inventory.skipped["mirror_ambiguous_driver"] += 1
                continue
        if stems[stem.casefold()] > 1:
            base = f"{stem}_{split}"
            stem = base
            suffix = 2
            while stem.casefold() in used_stems:
                stem = f"{base}_{suffix}"
                suffix += 1
            used_stems.add(stem.casefold())
        number = video.stem.removeprefix(view)
        driver = f"dnam_{split}_{activity}_{number}"
        if driver in assignments:
            raise ValueError(f"{video}: duplicate clip group {driver!r}")
        if len(participants) == 1:
            driver = f"dnam_vp{participants[0]}"
            if assignments.get(driver, assigned_split) != assigned_split:
                raise ValueError(f"{split_file}: conflicting splits for {driver}")
        label = mapping[activity]
        fps = _video_fps(video, 30)
        duration = _video_frame_count(video) / fps
        inventory.recordings.append(
            Recording("dna_mirror", driver, video, "nir", fps=fps, stem_override=stem)
        )
        inventory.segments.append(
            Segment("dna_mirror", driver, video, 0, duration, activity, label, stem, "nir", "run")
        )
        assignments[driver] = assigned_split
        if split == "train" and split_file is None:
            by_label[label].append(driver)

    rng = Random(seed)
    for label in sorted(by_label):
        groups = by_label[label]
        count = round(len(groups) * val_fraction)
        if val_fraction and len(groups) > 1:
            count = max(1, min(len(groups) - 1, count))
        for driver in rng.sample(groups, count):
            assignments[driver] = "val"
    return inventory, assignments


def _eatsense_runs(
    path: Path,
    video: Path,
    fps: float,
    mapping: dict[str, str],
    adjustments: Counter[str],
    approach_window_s: float,
) -> list[Segment]:
    video_id = path.stem
    frames: dict[int, tuple[str, str]] = {}
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if not {"Project", "Action", "Imgs"}.issubset(reader.fieldnames or ()):
            raise ValueError(f"{path}: expected Project, Action and Imgs columns")
        for row in reader:
            action = (row["Action"] or "").strip()
            if action not in mapping:
                raise ValueError(f"{path}:{reader.line_num}: Unknown EatSense Action {action!r}")
            try:
                index = int(row["Imgs"] or "")
            except ValueError as exc:
                raise ValueError(f"{path}:{reader.line_num}: invalid Imgs") from exc
            project = (row["Project"] or "").strip()
            if index < 0 or (project and project != video_id):
                raise ValueError(f"{path}:{reader.line_num}: invalid Imgs or Project")
            label = mapping[action]
            if index in frames:
                if frames[index][1] != label:
                    raise ValueError(
                        f"{path}:{reader.line_num}: conflicting labels for frame {index}"
                    )
                adjustments["duplicate_eatsense_frame"] += 1
                continue
            frames[index] = (action, label)
    if not frames:
        raise ValueError(f"{path}: no annotated frames")

    # A constant frame index minus row offset means there is no gap in the run.
    runs = []
    for (_, label), group in groupby(
        enumerate(sorted(frames.items())), key=lambda item: (item[1][0] - item[0], item[1][1][1])
    ):
        batch = [frame for _, frame in group]
        first, last = batch[0][0], batch[-1][0]
        actions = dict.fromkeys(action for _, (action, _) in batch)
        runs.append(
            Segment(
                "eatsense",
                f"eatsense_{video_id[:8]}",
                video,
                first / fps,
                (last + 1) / fps,
                " | ".join(actions),
                label,
                f"eatsense:{video_id}:{first}",
                "rgb",
                kind="run",
            )
        )
    resolved = []
    for index, run in enumerate(runs):
        if run.label == "approach":
            label = "SKIP"
            if index + 1 < len(runs):
                following = runs[index + 1]
                action = following.source_label.partition(" | ")[0]
                if following.start_s - run.end_s <= approach_window_s + 1e-9:
                    label = {"eat it": "EATING", "drink": "DRINKING"}.get(action, "SKIP")
            run = replace(run, label=label)
        resolved.append(run)
    return resolved


def eatsense_segments(
    labels_dir: Path,
    videos_dir: Path,
    mapping: dict[str, str],
    fps: float = 15,
    *,
    approach_window_s: float = DEFAULT_APPROACH_WINDOW_S,
) -> Inventory:
    """Read frame-level labels and collapse consecutive frames of each mapped class."""
    inventory = Inventory()
    labels = sorted(labels_dir.glob("*.csv"))
    if not labels:
        raise FileNotFoundError(f"EatSense: no True3D CSVs in {labels_dir}")
    videos = {}
    for path in sorted(videos_dir.rglob("*")):
        if path.is_file() and (match := EATSENSE_VIDEO.fullmatch(path.name)):
            video_id = match[1] or match[2]
            if video_id in videos:
                raise ValueError(f"EatSense: duplicate video {video_id} in {videos_dir}")
            videos[video_id] = path
    for path in labels:
        video_id = path.stem
        if not re.fullmatch(EATSENSE_ID, video_id):
            raise ValueError(f"{path}: expected a dated EatSense video ID")
        video = videos.get(video_id)
        if video is None:
            inventory.missing.add(f"{videos_dir}: missing EatSense video {video_id}")
            # Validate labels even if the video has yet to be extracted.
            _eatsense_runs(
                path,
                videos_dir / f"{video_id}_anonymized.mp4",
                fps,
                mapping,
                inventory.skipped,
                approach_window_s,
            )
            continue
        native_fps = _video_fps(video, fps)
        inventory.recordings.append(
            Recording("eatsense", f"eatsense_{video_id[:8]}", video, "rgb", fps=native_fps)
        )
        inventory.segments.extend(
            _eatsense_runs(path, video, native_fps, mapping, inventory.skipped, approach_window_s)
        )
    return inventory


def _driveandact_rows(path: Path, required: set[str]) -> Iterator[tuple[str, dict[str, str]]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if missing := required - set(reader.fieldnames or ()):
            raise ValueError(f"{path}: missing columns {sorted(missing)}")
        for row in reader:
            yield f"{path}:{reader.line_num}", row


def driveandact_segments(
    annotations_csv: Path, videos_dir: Path, mapping: dict[str, str], fps: float = 15
) -> Inventory:
    """Combine the chunk rows of each annotation into a half-open video interval."""
    required = {
        "participant_id",
        "file_id",
        "annotation_id",
        "frame_start",
        "frame_end",
        "activity",
    }
    participants: dict[str, str] = {}
    runs: dict[tuple[str, str], tuple[str, int, int]] = {}
    for location, row in _driveandact_rows(annotations_csv, required):
        file_id, annotation_id = row["file_id"], row["annotation_id"]
        driver = f"dna_vp{row['participant_id']}"
        activity = row["activity"]
        if activity not in mapping:
            raise ValueError(f"{location}: Unknown Drive&Act activity {activity!r}")
        if participants.setdefault(file_id, driver) != driver:
            raise ValueError(f"{location}: conflicting participant for {file_id!r}")
        try:
            start, end = int(row["frame_start"]), int(row["frame_end"])
        except (TypeError, ValueError) as exc:
            raise ValueError(f"{location}: invalid Drive&Act frame indices") from exc
        if not 0 <= start <= end:
            raise ValueError(f"{location}: invalid Drive&Act frame range {start}–{end}")
        key = (file_id, annotation_id)
        if key in runs:
            previous_activity, first, last = runs[key]
            if previous_activity != activity:
                raise ValueError(f"{location}: conflicting activity for annotation {key!r}")
            start, end = min(first, start), max(last, end)
        runs[key] = (activity, start, end)

    inventory = Inventory()
    recordings = {}
    for file_id, driver in sorted(participants.items()):
        video = videos_dir / f"{file_id}.mp4"
        if not video.is_file():
            inventory.missing.add(f"{videos_dir}: missing Drive&Act video {file_id}")
            continue
        rec = Recording("driveandact", driver, video, "rgb", fps=_video_fps(video, fps))
        recordings[file_id] = rec
        inventory.recordings.append(rec)
    for (file_id, annotation_id), (activity, start, end) in runs.items():
        if rec := recordings.get(file_id):
            inventory.segments.append(
                Segment(
                    rec.source,
                    rec.driver_id,
                    rec.path,
                    start / rec.fps,
                    (end + 1) / rec.fps,
                    activity,
                    mapping[activity],
                    f"driveandact:{file_id}:{annotation_id}",
                    rec.modality,
                    kind="run",
                )
            )
    return inventory


def driveandact_split(split_dir: Path) -> dict[str, str]:
    """Read the participant assignments from the official split 0 CSVs."""
    assignments: dict[str, str] = {}
    for split in ("train", "val", "test"):
        path = split_dir / f"midlevel.chunks_90.split_0.{split}.csv"
        for location, row in _driveandact_rows(path, {"participant_id"}):
            driver = f"dna_vp{row['participant_id']}"
            previous = assignments.setdefault(driver, split)
            if previous != split:
                raise ValueError(f"{location}: {driver} appears in both {previous} and {split}")
    return assignments


def eatsense_events(segments: list[Segment], merge_gap_s: float = 3.0) -> list[Segment]:
    """Merge same-class events within each recording; retain raw runs separately."""
    events: dict[tuple[Path, str], list[Segment]] = {}
    for run in sorted(segments, key=lambda seg: seg.start_s):
        if run.label not in ("EATING", "DRINKING"):
            continue
        group = events.setdefault((run.video_path, run.label), [])
        if group and run.start_s - group[-1].end_s <= merge_gap_s + 1e-9:
            group[-1] = replace(group[-1], end_s=max(group[-1].end_s, run.end_s))
        else:
            group.append(replace(run, segment_id=f"{run.segment_id}:event", kind="event"))
    return [event for group in events.values() for event in group]


def eatsense_split(
    development: Inventory,
    official_test: Inventory,
    seed: int = 42,
    val_fraction: float = 0.2,
) -> dict[str, str]:
    """Use recording dates as a proxy for subjects."""
    counts = Counter(rec.driver_id for rec in development.recordings)
    test = {rec.driver_id for rec in official_test.recordings}
    if overlap := counts.keys() & test:
        raise ValueError(f"EatSense date leakage into official test: {sorted(overlap)}")
    if len(counts) < 2:
        raise ValueError("EatSense requires at least two development dates for train and val")
    fps = {rec.path: rec.fps for rec in development.recordings}
    eating: Counter[str] = Counter()
    for run in development.segments:
        if run.label == "EATING":
            eating[run.driver_id] += round((run.end_s - run.start_s) * fps[run.video_path])

    n_videos, n_eating = counts.total(), eating.total()
    rng = Random(seed)
    dates = sorted(counts)
    best = float("inf")
    validation: set[str] = set()
    # Try seeded date orders and score each prefix against both validation targets.
    for _ in range(512):
        rng.shuffle(dates)
        videos = frames = 0
        for index, date in enumerate(dates[:-1], start=1):
            videos += counts[date]
            frames += eating[date]
            error = abs(videos / n_videos - val_fraction)
            if n_eating:
                error += abs(frames / n_eating - val_fraction)
            if error < best:
                best, validation = error, set(dates[:index])
    return {
        date: "test" if date in test else "val" if date in validation else "train"
        for date in sorted(counts.keys() | test)
    }
