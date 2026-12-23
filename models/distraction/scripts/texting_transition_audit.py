"""Train-only OOF transition audit. No media, val, or test.

CLI (models/distraction, PYTHONPATH=scripts):
    python scripts/texting_transition_audit.py [--root PATH]

Join OUT/oof-v1/hard.npz to records('train') events with targets,
video_ids and times. Join sparse PATH/phone-train/v{i}.npz on t for
matched timestamps only. Writes PATH/negative-v1/transitions.json.
"""

import argparse
import json
from pathlib import Path

import numpy as np
from texting_mined_fit import HARD_NEG, HARD_POS
from texting_phone_fit import CLOCK_TOL, PHONE_POS, TEXTING
from texting_raw import targets
from texting_wide_data import OUT, records

EDGE = 2.0
MARGIN = 0.5
MAX_SPAN = 35.0


def save_json(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    part = path.with_suffix(".part")
    part.write_text(json.dumps(payload, indent=2), encoding="utf-8")
    part.replace(path)


def tally(mask, hard):
    n = int(np.asarray(mask).sum())
    flagged = int((np.asarray(mask) & np.asarray(hard)).sum())
    return dict(frames=n, hard=flagged, hard_rate=(flagged / n if n else None))


def visible(mask, matched, phone):
    chosen = np.asarray(mask) & np.asarray(matched)
    n = int(chosen.sum())
    seen = int((chosen & (np.asarray(phone) >= PHONE_POS)).sum())
    return dict(matched=n, visible=seen, visible_rate=(seen / n if n else None))


def load_hard(root):
    with np.load(Path(root) / "oof-v1" / "hard.npz") as saved:
        video_ids = np.asarray(saved["video_ids"])
        times = np.asarray(saved["times"], dtype=float)
        labels = np.asarray(saved["labels"])
        p = np.asarray(saved["p"], dtype=float)
    n = len(times)
    if n == 0 or labels.shape != (n,) or video_ids.shape != (n,) or p.shape != (n,):
        raise ValueError("hard")
    if not np.issubdtype(video_ids.dtype, np.integer):
        raise ValueError("video_ids")
    if not np.isin(labels, np.arange(16)).all():
        raise ValueError("labels")
    if not (np.isfinite(times).all() and np.isfinite(p).all()):
        raise ValueError("finite")
    if len(set(zip(video_ids.tolist(), times.tolist(), strict=True))) != n:
        raise ValueError("duplicate timestamp")
    return video_ids.astype(np.int64), times, labels.astype(np.int64), p


def join_events(videos, video_ids, times, labels):
    if np.any(video_ids < 0) or np.any(video_ids >= len(videos)):
        raise ValueError("video_ids")
    assignment = np.full(len(times), -1, dtype=np.int16)
    start = np.full(len(times), np.nan)
    end = np.full(len(times), np.nan)
    for i, video in enumerate(videos):
        idx = np.flatnonzero(video_ids == i)
        if not len(idx):
            continue
        assigned = targets(video["events"], times[idx])
        assignment[idx] = assigned
        ok = assigned >= 0
        if not ok.any():
            continue
        rows = np.asarray(video["events"], dtype=float)[assigned[ok]]
        start[idx[ok]] = rows[:, 0]
        end[idx[ok]] = rows[:, 1]
        if not np.array_equal(rows[:, 2].astype(int), labels[idx[ok]]):
            raise ValueError("labels")
    return assignment, start, end


def read_shard(path, video):
    with np.load(path) as shard:
        source = shard["source"].item()
        clock = np.asarray(shard["t"], dtype=float)
        label = np.asarray(shard["label"])
        phone = np.asarray(shard["phone"], dtype=float)
    if source != video["file"]:
        raise ValueError("source")
    if phone.shape != clock.shape or label.shape != clock.shape:
        raise ValueError("shape")
    if not (np.isfinite(clock).all() and np.isfinite(phone).all()):
        raise ValueError("finite")
    if len(clock) > 1 and np.any(np.diff(clock) <= 0):
        raise ValueError("clock")
    return clock, label.astype(int), phone


def join_phone(root, videos, video_ids, times, labels):
    phone = np.full(len(times), np.nan)
    matched = np.zeros(len(times), dtype=bool)
    for i, video in enumerate(videos):
        path = Path(root) / "phone-train" / f"v{i}.npz"
        idx = np.flatnonzero(video_ids == i)
        if not path.exists():
            if len(idx):
                raise ValueError("phone-train")
            continue
        clock, lab, score = read_shard(path, video)
        used = set()
        for j in idx.tolist():
            if not len(clock):
                continue
            k = int(np.argmin(np.abs(clock - times[j])))
            if abs(float(clock[k]) - float(times[j])) > CLOCK_TOL:
                continue
            if k in used:
                raise ValueError("clock")
            used.add(k)
            if int(lab[k]) != int(labels[j]):
                raise ValueError("label")
            phone[j] = score[k]
            matched[j] = True
    return phone, matched


def unusable_intervals(videos):
    count = 0
    for video in videos:
        for start, end, _label in video["events"]:
            span = float(end) - float(start)
            if span > MAX_SPAN or span <= 2 * MARGIN:
                count += 1
    return count


def edges(assignment, times, start, end):
    known = assignment >= 0
    early = known & ((times - start) < EDGE)
    late = known & ((end - times) < EDGE)
    middle = known & ((times - start) >= EDGE) & ((end - times) >= EDGE)
    return early, late, middle, early | late


def report(videos, times, labels, p, assignment, start, end, phone, matched):
    hard_pos = np.isin(labels, list(TEXTING))
    hard = (hard_pos & (p <= HARD_POS)) | (~hard_pos & (p >= HARD_NEG))
    early, late, middle, near = edges(assignment, times, start, end)
    known = assignment >= 0
    span = end - start
    by_action = {}
    for action in range(16):
        mask = labels == action
        if not mask.any():
            continue
        by_action[str(action)] = dict(
            **tally(mask, hard),
            near_edge=tally(mask & near, hard),
            early=tally(mask & early, hard),
            late=tally(mask & late, hard),
            middle=tally(mask & middle, hard),
        )
    return dict(
        frames=int(len(labels)),
        videos=int(len(videos)),
        conflicts=int((assignment == -2).sum()),
        unlabeled=int((assignment == -1).sum()),
        unusable_intervals=unusable_intervals(videos),
        unusable_frames=int((known & ((span > MAX_SPAN) | (span <= 2 * MARGIN))).sum()),
        hard=int(hard.sum()),
        hard_rate=(float(hard.mean()) if len(hard) else None),
        by_action=by_action,
        edges=dict(
            near_edge=tally(near, hard),
            early=tally(early, hard),
            late=tally(late, hard),
            middle=tally(middle, hard),
        ),
        phone=dict(
            matched=int(matched.sum()),
            hard_positive=visible(hard_pos & (p <= HARD_POS), matched, phone),
            other_texting=visible(hard_pos & (p > HARD_POS), matched, phone),
        ),
    )


def run(root=None):
    root = Path(OUT if root is None else root)
    videos = records("train")
    video_ids, times, labels, p = load_hard(root)
    assignment, start, end = join_events(videos, video_ids, times, labels)
    phone, matched = join_phone(root, videos, video_ids, times, labels)
    payload = report(videos, times, labels, p, assignment, start, end, phone, matched)
    save_json(root / "negative-v1" / "transitions.json", payload)
    return payload


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", type=Path, default=None, help="wide OUT root (default OUT)")
    args = parser.parse_args(argv)
    return run(args.root)


if __name__ == "__main__":
    main()
