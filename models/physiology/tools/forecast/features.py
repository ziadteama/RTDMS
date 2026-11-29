"""Causal one-second Garmin HR replay and forecast row construction."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

_TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_TOOLS.parent / "src"), str(_TOOLS)]

from dms_physiology.garmin_rr import Arrival, RrFrame, RrPacket  # noqa: E402
from dms_physiology.hr_stream import BASELINE_S, BUFFER_S, HrStream  # noqa: E402
from mpddf_pilot import BAD_LABELS  # noqa: E402

_STREAM_KEYS = ("hr", "hr_clean", "labels", "rr_t", "rr_ms", "rr_keep")
_WINDOW_MINUTES = (5, 15, 30)
_ROW_COLUMNS = (
    "subject", "t_s", "time_hours", "hr_bpm", "quality", "hr_delta_bpm",
    "hr_trend_bpm_per_10min", *(f"hr_slope_{m}m" for m in _WINDOW_MINUTES),
    "hr_sd_5m", "now_awake", "onset_s", "unknown_s",
)


def load_streams(npz_path: str | Path) -> dict[int, dict[str, np.ndarray]]:
    """Load each subject's arrays under the unprefixed Garmin archive keys."""
    with np.load(npz_path, allow_pickle=False) as archive:
        return {
            int(sid): {key: archive[f"s{sid:02d}_{key}"] for key in _STREAM_KEYS}
            for sid in archive["subjects"]
        }


def _window_features(hr: np.ndarray, t_s: int) -> dict[str, float]:
    """Use available samples in (t_s - window, t_s] on their original time grid."""
    features = {}
    for minutes in _WINDOW_MINUTES:
        duration = minutes * 60
        window = hr[max(0, t_s - duration):t_s]
        present = np.flatnonzero(np.isfinite(window) & (window > 0))
        slope = sd = float("nan")
        if len(present) >= 0.6 * duration:
            values = window[present].astype(float, copy=False)
            times = present - present.mean()
            slope = float(BUFFER_S * (times @ (values - values.mean())) / (times @ times))
            sd = float(values.std())
        features[f"hr_slope_{minutes}m"] = slope
        if minutes == _WINDOW_MINUTES[0]:
            features["hr_sd_5m"] = sd
    return features


def _future_seconds(mask: np.ndarray) -> np.ndarray:
    """Find the first matching second strictly after each index, or the record end."""
    matches = np.flatnonzero(mask)
    lookup = np.append(matches, len(mask))
    return lookup[np.searchsorted(matches, np.arange(len(mask)), side="right")]


def _frame(t_s: int, bpm: int | None) -> RrFrame:
    packet = RrPacket(
        seq=t_s % (1 << 16), watch_ms=(t_s * 1000) % (1 << 32), hr_bpm=bpm,
        rr_ms=(), version=2, contact=True, motion=0,
    )
    return RrFrame(packet, float(t_s), 0.0, Arrival.NEW, 0, False, 1)


def _subject_rows(sid: int, hr: np.ndarray, labels: np.ndarray, step_s: int):
    if hr.ndim != 1 or labels.shape != hr.shape:
        raise ValueError(f"S{sid:02d}: expected aligned one-dimensional HR and labels")
    unknown = np.isin(labels, [-1, *BAD_LABELS])
    onsets = _future_seconds((labels >= 2) & ~unknown)
    unknowns = _future_seconds(unknown)
    stream = HrStream()
    # Garmin-like HR samples are stamped at the right endpoint of each second.
    for t_s, value in enumerate(hr, start=1):
        bpm = int(round(float(value))) if np.isfinite(value) and value > 0 else None
        stream.add(_frame(t_s, bpm), float(t_s))
        if t_s <= BASELINE_S or t_s >= len(labels) or t_s % step_s:
            continue
        snapshot = stream.snapshot(float(t_s))
        if (snapshot.quality != "good" or snapshot.hr_delta_bpm is None
                or snapshot.hr_trend_bpm_per_10min is None):
            continue
        yield {
            "subject": sid,
            "t_s": t_s,
            "time_hours": t_s / 3600,
            "hr_bpm": snapshot.hr_bpm,
            "quality": snapshot.quality,
            "hr_delta_bpm": snapshot.hr_delta_bpm,
            "hr_trend_bpm_per_10min": snapshot.hr_trend_bpm_per_10min,
            **_window_features(hr, t_s),
            "now_awake": bool(np.all(labels[t_s - 59:t_s + 1] == 0)),
            "onset_s": float(onsets[t_s]) if onsets[t_s] < len(labels) else np.nan,
            "unknown_s": int(unknowns[t_s]),
        }


def build_rows(
    streams: dict[int, dict[str, np.ndarray]], step_s: int = 10, clean: bool = False
) -> pd.DataFrame:
    """Replay each subject and emit eligible snapshots on the recording-time grid."""
    if not isinstance(step_s, (int, np.integer)) or step_s <= 0:
        raise ValueError("step_s must be a positive integer")
    channel = "hr_clean" if clean else "hr"
    rows = (
        row for sid, arrays in streams.items()
        for row in _subject_rows(sid, arrays[channel], arrays["labels"], step_s)
    )
    return pd.DataFrame.from_records(rows, columns=_ROW_COLUMNS)
