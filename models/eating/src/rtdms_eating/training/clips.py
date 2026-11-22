"""Aggregate frame probabilities and score whole, single-label clips."""

import csv
from collections import Counter, defaultdict
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path
from statistics import mean

from rtdms_eating import CLASSES

ACTIVITIES = ("EATING", "DRINKING")
DEFAULT_ENTER = dict(zip(ACTIVITIES, (0.7, 0.5), strict=True))


@dataclass(frozen=True)
class Clip:
    label: str
    source_label: str
    eating: float
    drinking: float

    def predict(self, enter: dict[str, float]) -> str:
        if self.eating >= self.drinking and self.eating >= enter["EATING"]:
            return "EATING"
        if self.drinking >= self.eating and self.drinking >= enter["DRINKING"]:
            return "DRINKING"
        return "NORMAL"


def _rows(path: Path, split: str, source: str, *fields: str) -> Iterator[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        if missing := {"split", "source", "video", *fields} - set(reader.fieldnames or ()):
            raise ValueError(f"{path}: missing columns {', '.join(sorted(missing))}")
        for row in reader:
            if row["split"] == split and row["source"] == source:
                yield row


def load_clips(
    probs: Path, segments: Path, split: str, source: str
) -> tuple[list[Clip], list[str]]:
    """Return scored clips and labelled videos without any exported probabilities."""
    truth = {}
    for row in _rows(segments, split, source, "kind", "label", "source_label"):
        if row["kind"] != "run":
            continue
        video, label = row["video"], row["label"]
        if label not in (*CLASSES, "SKIP"):
            raise ValueError(f"{segments}: invalid clip label {label!r}")
        if video in truth:
            raise ValueError(f"{segments}: expected one run per clip for {video}")
        truth[video] = (label, row["source_label"])
    if not truth:
        raise ValueError(f"{segments}: no clip runs for {source}/{split}")

    frames: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for row in _rows(probs, split, source, "p_EATING", "p_DRINKING"):
        video = row["video"]
        if video in truth and truth[video][0] != "SKIP":
            eating, drinking = float(row["p_EATING"]), float(row["p_DRINKING"])
            if not (0 <= eating <= 1 and 0 <= drinking <= 1):
                raise ValueError(f"{probs}: probabilities outside [0, 1] for {video}")
            frames[video].append((eating, drinking))

    clips, missing = [], []
    for video, (label, activity) in truth.items():
        if label == "SKIP":
            continue
        if video not in frames:
            missing.append(video)
            continue
        eating, drinking = map(mean, zip(*frames[video], strict=True))
        clips.append(Clip(label, activity, eating, drinking))
    return clips, sorted(missing)


def _pct(count: int, total: int) -> float | None:
    return 100 * count / total if total else None


def score_clips(clips: list[Clip], enter: dict[str, float]) -> dict:
    confusion = {label: dict.fromkeys(CLASSES, 0) for label in CLASSES}
    by_activity: dict[str, Counter[str]] = defaultdict(Counter)
    for clip in clips:
        predicted = clip.predict(enter)
        confusion[clip.label][predicted] += 1
        if clip.label == "NORMAL":
            by_activity[clip.source_label][predicted] += 1
    totals = {label: sum(confusion[label].values()) for label in CLASSES}
    return {
        "enter": enter,
        "recall": {
            label: {
                "caught": confusion[label][label],
                "total": totals[label],
                "pct": _pct(confusion[label][label], totals[label]),
            }
            for label in CLASSES
        },
        "confusion": confusion,
        "normal_false_flags": {
            label: {
                "count": confusion["NORMAL"][label],
                "pct": _pct(confusion["NORMAL"][label], totals["NORMAL"]),
            }
            for label in ACTIVITIES
        },
        "normal_false_flags_by_source_label": {
            activity: {"total": counts.total(), **{label: counts[label] for label in ACTIVITIES}}
            for activity, counts in sorted(by_activity.items())
        },
    }


def sweep_clips(
    clips: list[Clip],
    grid: dict[str, list[float]],
    fa_budget_pct: float,
    enter: dict[str, float] | None = None,
) -> dict:
    """Maximize recall, breaking ties by fewer false flags and then higher threshold."""
    totals = Counter(clip.label for clip in clips)
    selected = dict(DEFAULT_ENTER if enter is None else enter)
    best = {}
    # EATING takes precedence on ties, so its result is independent of the DRINKING threshold.
    for label in ACTIVITIES:
        if label not in grid:
            continue
        candidates = []
        for threshold in grid[label]:
            trial = {**selected, label: threshold}
            flagged = Counter(clip.label for clip in clips if clip.predict(trial) == label)
            rate = _pct(flagged["NORMAL"], totals["NORMAL"])
            if rate is not None and rate <= fa_budget_pct and totals[label]:
                candidates.append((flagged[label], -rate, threshold))
        if candidates:
            caught, negative_rate, threshold = max(candidates)
            selected[label] = threshold
            best[label] = {
                "enter": threshold,
                "caught": caught,
                "total": totals[label],
                "recall_pct": _pct(caught, totals[label]),
                "false_flag_pct": -negative_rate,
            }
        else:
            best[label] = None
    return {"fa_budget_pct": fa_budget_pct, "best": best}
