"""Read SynDD A1 annotations and DAD front IR clip inventories."""

import csv
import re
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

CLASSES = ("NORMAL", "EATING", "DRINKING")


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


@dataclass(frozen=True)
class Recording:
    source: str
    driver_id: str
    path: Path
    modality: str
    images: tuple[tuple[int, Path], ...] = ()
    fps: float = 0

    @property
    def stem(self) -> str:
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
