"""RAM-only training windows on the same 5 Hz mirror clock as replay."""

import numpy as np
from texting_raw import targets
from texting_wide_data import clean, records
from texting_wide_masks import stream


def windows(video, rng):
    events = video["events"]
    if not events:
        return
    times, images = stream(video)
    assignment = targets(events, times)
    a, b, labels = np.asarray(events)[assignment.clip(min=0)].T
    keep = (assignment >= 0) & (times >= a + 0.5) & (times < b - 0.5) & (b - a <= 35)
    idx = np.flatnonzero(keep)
    cuts = (
        (np.diff(idx) != 1)
        | (np.diff(assignment[idx]) != 0)
        | ~np.isclose(np.diff(times[idx]), 0.2, atol=1e-4, rtol=0)
    )
    for segment in np.split(idx, np.flatnonzero(cuts) + 1):
        if len(segment) < 3:
            continue
        start = rng.integers(len(segment) - 19) if len(segment) > 20 else 0
        selected = segment[start : start + 20]
        # Advanced indexing copies only the selected frames out of the video buffer.
        yield clean(images[selected]), labels[selected].astype(np.int64), times[selected]


def collect(seed=411):
    """Return images, raw labels, driver IDs, unique segment IDs and source seconds."""
    rng = np.random.default_rng(seed)
    rows = []
    for video in records("train"):
        for images, labels, times in windows(video, rng):
            drivers = np.full(len(times), str(video["driver"]))
            ids = np.full(len(times), len(rows), dtype=np.int64)
            rows.append((images, labels, drivers, ids, times))
    if not rows:
        raise ValueError("no training windows")
    return tuple(np.concatenate(column) for column in zip(*rows, strict=True))
