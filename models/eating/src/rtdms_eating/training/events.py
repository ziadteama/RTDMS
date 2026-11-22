"""Replay whole-video probability dumps and score activity intervals."""

import csv
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import dataclass, replace
from itertools import product
from math import isfinite
from pathlib import Path
from statistics import mean
from typing import Any

import numpy as np

from rtdms_eating import CLASSES
from rtdms_eating.inference.temporal_filter import (
    ACTIVITIES,
    FilterParams,
    Probabilities,
    TemporalFilter,
)

StreamKey = tuple[str, str]


@dataclass(frozen=True)
class Stream:
    source: str
    frames: Sequence[tuple[float, Probabilities | None]]


@dataclass(frozen=True)
class Segment:
    driver: str
    video: str
    start: float
    end: float
    label: str
    source_label: str
    kind: str = "segment"


@dataclass(frozen=True)
class Interval:
    label: str
    start: float
    end: float
    peak_confidence: float


Streams = Mapping[StreamKey, Stream]
Predictions = Mapping[StreamKey, tuple[list[Interval], float]]


def load_probs(
    path: str | Path,
    split: str | None = None,
    *,
    source: str | None = None,
) -> dict[StreamKey, Stream]:
    frames: dict[StreamKey, list[tuple[float, Probabilities | None]]] = defaultdict(list)
    sources: dict[StreamKey, str] = {}
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if split is not None and row["split"] != split:
                continue
            if source is not None and row["source"] != source:
                continue
            key = row["driver"], row["video"]
            if sources.setdefault(key, row["source"]) != row["source"]:
                raise ValueError(f"{key}: mixed sources for one stream")
            normal, eating, drinking = (row[f"p_{name}"].strip() for name in CLASSES)
            probs = (
                None
                if not (normal or eating or drinking)
                else (float(normal), float(eating), float(drinking))
            )
            frames[key].append((float(row["t_s"]), probs))
    return {
        key: Stream(sources[key], sorted(samples, key=lambda sample: sample[0]))
        for key, samples in frames.items()
    }


def load_segments(path: str | Path, split: str, *, source: str | None = None) -> list[Segment]:
    segments = []
    with Path(path).open(encoding="utf-8-sig", newline="") as file:
        for row in csv.DictReader(file):
            if row["split"] != split:
                continue
            if source is not None and row["source"] != source:
                continue
            start, end = float(row["start_s"]), float(row["end_s"])
            if not (isfinite(start) and isfinite(end) and start <= end):
                raise ValueError(f"invalid segment bounds for {row['segment_id']}")
            segments.append(
                Segment(
                    row["driver"],
                    row["video"],
                    start,
                    end,
                    row["label"],
                    row["source_label"],
                    row.get("kind") or "segment",
                )
            )
    return segments


def replay(
    stream: Stream, params: FilterParams, *, end_s: float | None = None
) -> tuple[list[Interval], float]:
    """Close the final state at the supplied video end or last sample timestamp."""
    filt = TemporalFilter(params)
    intervals: list[Interval] = []
    uncertain = 0.0
    state = None
    start = peak = last = 0.0
    for t, probs in stream.frames:
        output = filt.update(t, probs)
        if output.state != state:
            if state in CLASSES:
                intervals.append(Interval(state, start, t, peak))
            elif state == "UNCERTAIN":
                uncertain += t - start
            state, start, peak = output.state, t, output.confidence
        else:
            peak = max(peak, output.confidence)
        last = t
    if end_s is not None:
        if end_s < last:
            raise ValueError("video end precedes the last probability timestamp")
        last = end_s
    if state in CLASSES:
        intervals.append(Interval(state, start, last, peak))
    elif state == "UNCERTAIN":
        uncertain += last - start
    return intervals, uncertain


def _overlaps(interval: Interval, event: Segment, before: float, after: float) -> bool:
    return interval.start <= event.end + after and interval.end >= event.start - before


def _union_seconds(ranges: Iterable[tuple[float, float]]) -> float:
    end = -float("inf")
    seconds = 0.0
    for left, right in sorted(ranges):
        seconds += max(0.0, right - max(left, end))
        end = max(end, right)
    return seconds


def _attribution(interval: Interval, segments: Sequence[Segment]) -> str:
    ranges: dict[str, list[tuple[float, float]]] = defaultdict(list)
    for event in segments:
        left, right = max(event.start, interval.start), min(event.end, interval.end)
        if left < right and event.label != "SKIP":
            ranges[event.source_label or "UNLABELLED"].append((left, right))
    return max(
        sorted(ranges), key=lambda label: _union_seconds(ranges[label]), default="UNLABELLED"
    )


def _ignore_prediction(interval: Interval, segments: Sequence[Segment]) -> bool:
    labels = {
        event.label
        for event in segments
        if max(interval.start, event.start) < min(interval.end, event.end)
    }
    return labels == {"SKIP"}


def _ratio(numerator: float, denominator: float) -> float | None:
    return numerator / denominator if denominator > 0 else None


def _index(segments: Sequence[Segment]) -> dict[StreamKey, list[Segment]]:
    groups: dict[StreamKey, list[Segment]] = defaultdict(list)
    for event in segments:
        groups[event.driver, event.video].append(event)
    return groups


def _summarize(
    pred: Predictions,
    segments: Mapping[StreamKey, Sequence[Segment]],
    streams: Streams,
    grace_s: float,
    enabled_activities: Sequence[str],
) -> dict[str, Any]:
    seconds = sum(s.frames[-1][0] - s.frames[0][0] for s in streams.values() if s.frames)
    uncertain = sum(pred[key][1] for key in streams)
    classes = {}
    for label in ACTIVITIES:
        enabled = label in enabled_activities
        n_events = wrong_class = predicted = true_positive = 0
        delays: list[float] = []
        breakdown: dict[str, int] = defaultdict(int)
        target_seconds = 0.0
        for key, stream in streams.items():
            if not stream.frames:
                continue
            start, end = stream.frames[0][0], stream.frames[-1][0]
            annotations = segments.get(key, ())
            runs = [event for event in annotations if event.kind != "event"]
            targets = [
                event for event in annotations if event.kind != "run" and event.label == label
            ]
            ignore = any(event.label == "SKIP" for event in runs)
            intervals = [
                interval
                for interval in pred[key][0]
                if interval.label in enabled_activities
                and (not ignore or not _ignore_prediction(interval, runs))
            ]
            matching = [interval for interval in intervals if interval.label == label]
            other = [i for i in intervals if i.label in ACTIVITIES and i.label != label]
            n_events += len(targets)
            target_seconds += _union_seconds(
                (max(start, event.start), min(end, event.end))
                for event in runs
                if event.label == label
            )
            if not enabled:
                continue
            for event in targets:
                onset = min(
                    (i.start for i in matching if _overlaps(i, event, 0, grace_s)), default=None
                )
                if onset is not None:
                    delays.append(onset - event.start)
                elif any(_overlaps(i, event, 0, grace_s) for i in other):
                    wrong_class += 1
            predicted += len(matching)
            for interval in matching:
                if any(_overlaps(interval, event, grace_s, grace_s) for event in targets):
                    true_positive += 1
                else:
                    breakdown[_attribution(interval, runs)] += 1

        false_alarms = predicted - true_positive
        non_target = max(0.0, seconds - target_seconds)
        classes[label] = {
            "status": "enabled" if enabled else "disabled",
            "n_events": n_events,
            "caught": len(delays) if enabled else None,
            "recall": _ratio(len(delays), n_events) if enabled else None,
            "wrong_class": wrong_class if enabled else None,
            "delay_median_s": float(np.median(delays)) if delays else None,
            "delay_p90_s": float(np.percentile(delays, 90)) if delays else None,
            "predicted_intervals": predicted,
            "true_positive_intervals": true_positive,
            "false_alarms": false_alarms,
            "non_target_seconds": non_target,
            "fa_per_hour": _ratio(3600 * false_alarms, non_target) if enabled else None,
            "precision": _ratio(true_positive, predicted),
            "fa_breakdown": dict(sorted(breakdown.items())),
        }
    return {
        "classes": classes,
        "stream_seconds": seconds,
        "uncertain_seconds": uncertain,
        "uncertain_fraction": _ratio(uncertain, seconds),
    }


def score(
    pred: Predictions,
    segments: Sequence[Segment],
    streams: Streams,
    grace_s: float = 2.0,
    *,
    enabled_activities: Sequence[str] = ACTIVITIES,
) -> dict[str, Any]:
    """Score annotations for observed videos, including clips without target events."""
    if not isfinite(grace_s) or grace_s < 0:
        raise ValueError("grace_s must be finite and nonnegative")
    indexed = _index(segments)
    result = _summarize(pred, indexed, streams, grace_s, enabled_activities)
    for field in ("driver", "source"):
        groups: dict[str, dict[StreamKey, Stream]] = defaultdict(dict)
        for key, stream in streams.items():
            groups[key[0] if field == "driver" else stream.source][key] = stream
        result[f"per_{field}"] = {
            name: _summarize(pred, indexed, group, grace_s, enabled_activities)
            for name, group in sorted(groups.items())
        }
    return result


def _summarize_ebdd(videos: Sequence[tuple[Segment, int, float]], enabled: bool) -> dict[str, Any]:
    eating = [
        (count, seconds / (seg.end - seg.start))
        for seg, count, seconds in videos
        if seg.label == "EATING"
    ]
    negative_seconds = sum(seg.end - seg.start for seg, _, _ in videos if seg.label == "NORMAL")
    false_alarms = sum(count for seg, count, _ in videos if seg.label == "NORMAL")
    caught = sum(count > 0 for count, _ in eating)
    return {
        "status": "enabled" if enabled else "disabled",
        "videos": len(videos),
        "eating_videos": len(eating),
        "caught": caught if enabled else None,
        "recall": _ratio(caught, len(eating)) if enabled else None,
        "mean_eating_fraction": mean(fraction for _, fraction in eating)
        if enabled and eating
        else None,
        "false_alarms": false_alarms if enabled else None,
        "non_eating_seconds": negative_seconds,
        "fa_per_hour": _ratio(3600 * false_alarms, negative_seconds) if enabled else None,
    }


def score_ebdd(
    streams: Streams, segments: Sequence[Segment], params: FilterParams
) -> dict[str, Any]:
    """Score one label per EBDD video, with whole-video exposure time."""
    indexed = _index(segments)
    if not streams or streams.keys() != indexed.keys():
        missing = sorted(indexed.keys() - streams.keys())
        extra = sorted(streams.keys() - indexed.keys())
        raise ValueError(
            f"EBDD streams must match labelled videos (missing={missing}, extra={extra})"
        )
    enabled = "EATING" in params.enabled_activities
    videos = []
    for key, stream in streams.items():
        annotations = indexed[key]
        if len(annotations) != 1:
            raise ValueError(f"{key}: expected one EBDD whole-video segment")
        (seg,) = annotations
        if (
            seg.kind != "segment"
            or seg.label not in ("EATING", "NORMAL")
            or seg.start != 0
            or not isfinite(seg.end)
            or seg.end <= 0
        ):
            raise ValueError(f"{key}: invalid EBDD whole-video segment")
        if stream.source != "ebdd" or not stream.frames:
            raise ValueError(f"{key}: expected a nonempty EBDD stream")
        intervals, _ = replay(stream, params, end_s=seg.end)
        eating = [i for i in intervals if i.label == "EATING"]
        videos.append((seg, len(eating), sum(i.end - i.start for i in eating)))

    report = _summarize_ebdd(videos, enabled)
    for name, attr in (("per_driver", "driver"), ("per_label", "source_label")):
        groups = defaultdict(list)
        for video in videos:
            groups[getattr(video[0], attr)].append(video)
        report[name] = {
            group: _summarize_ebdd(rows, enabled) for group, rows in sorted(groups.items())
        }
    return report


def _validate_grid(grid: Mapping[str, Sequence[float]], defaults: Mapping[str, float]) -> None:
    if not grid or grid.keys() - defaults.keys():
        raise ValueError(f"grid must use keys from {', '.join(defaults)}")
    for key, values in grid.items():
        if (
            not isinstance(values, (list, tuple))
            or not values
            or any(type(value) not in (float, int) or not isfinite(value) for value in values)
        ):
            raise ValueError(f"{key}: expected a nonempty list of finite numbers")


def sweep_ebdd(
    streams: Streams,
    segments: Sequence[Segment],
    grid: Mapping[str, Sequence[float]],
    *,
    base: FilterParams,
    split: str,
) -> list[dict[str, Any]]:
    if split != "val":
        raise ValueError("EBDD sweeps are allowed only on the val split")
    defaults = {"enter_EATING": base.enter["EATING"], "min_on_s": base.min_on_s}
    _validate_grid(grid, defaults)
    rows = []
    for enter, min_on in product(*(grid.get(key, [value]) for key, value in defaults.items())):
        params = replace(base, enter={**base.enter, "EATING": enter}, min_on_s=min_on)
        metrics = score_ebdd(streams, segments, params)
        rows.append(
            {
                "enter_EATING": enter,
                "min_on_s": min_on,
                "EATING_recall": metrics["recall"],
                "EATING_fa_per_hour": metrics["fa_per_hour"],
                "caught": metrics["caught"],
                "eating_videos": metrics["eating_videos"],
                "mean_eating_fraction": metrics["mean_eating_fraction"],
                "false_alarms": metrics["false_alarms"],
            }
        )
    return rows


def sweep(
    probs: Streams,
    segments: Sequence[Segment],
    grid: Mapping[str, Sequence[float]],
    *,
    base: FilterParams | None = None,
    grace_s: float = 2.0,
) -> list[dict[str, Any]]:
    """Sweep independent thresholds for both activities and shared timing settings."""
    if not isfinite(grace_s) or grace_s < 0:
        raise ValueError("grace_s must be finite and nonnegative")
    base = base if base is not None else FilterParams()
    defaults = {
        "enter_EATING": base.enter["EATING"],
        "enter_DRINKING": base.enter["DRINKING"],
        "min_on_s": base.min_on_s,
        "ema_tau_s": base.ema_tau_s,
    }
    _validate_grid(grid, defaults)
    indexed = _index(segments)
    rows = []
    for eating, drinking, min_on, tau in product(
        *(grid.get(key, [default]) for key, default in defaults.items())
    ):
        params = replace(
            base, enter={"EATING": eating, "DRINKING": drinking}, min_on_s=min_on, ema_tau_s=tau
        )
        replayed = {key: replay(stream, params) for key, stream in probs.items()}
        metrics = _summarize(replayed, indexed, probs, grace_s, params.enabled_activities)[
            "classes"
        ]
        row = dict(zip(defaults, (eating, drinking, min_on, tau), strict=True))
        for label in ACTIVITIES:
            for metric in ("recall", "fa_per_hour", "precision"):
                row[f"{label}_{metric}"] = metrics[label][metric]
        rows.append(row)
    return rows


def select_best(
    rows: Sequence[dict[str, Any]], label: str, budget: float = 5.0
) -> dict[str, Any] | None:
    """Choose the highest recall for one class within its FA/h budget."""
    recall, fa = f"{label}_recall", f"{label}_fa_per_hour"
    return max(
        (r for r in rows if r[recall] is not None and r[fa] is not None and r[fa] <= budget),
        key=lambda r: (r[recall], -r[fa]),
        default=None,
    )
