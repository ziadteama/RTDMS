"""Causal Garmin RR replay and quality-gated HRV forecast features."""

from __future__ import annotations

import sys
from pathlib import Path

import numpy as np
import pandas as pd

_HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(_HERE.parent.parent / "src"), str(_HERE)]

from dms_physiology.garmin_hrv import HrvState, RrHrv  # noqa: E402
from dms_physiology.garmin_rr import RrPacket, SequenceTracker  # noqa: E402

HRV_COLUMNS = [
    "rmssd_ms", "sdnn_ms", "pnn50", "rmssd_trend_10m", "sdnn_trend_10m",
]
_ROW_COLUMNS = ["subject", "t_s", *HRV_COLUMNS, "hrv_coverage", "hrv_state"]


def _packet(second: int, rr_ms: tuple[int, ...]) -> RrPacket:
    return RrPacket(
        seq=second, watch_ms=second * 1000, hr_bpm=None, rr_ms=rr_ms,
        version=2, contact=True, motion=0,
    )


def _beats_by_second(arrays: dict[str, np.ndarray], clean: bool) -> dict[int, tuple[int, ...]]:
    times = np.asarray(arrays["rr_t"], dtype=float)
    values = np.asarray(arrays["rr_ms"], dtype=int)
    keep = np.asarray(arrays["rr_keep"], dtype=bool)
    selected = np.ones(len(times), dtype=bool) if clean else keep
    grouped: dict[int, list[int]] = {}
    for time, value in zip(times[selected], values[selected], strict=True):
        grouped.setdefault(int(np.floor(time)) + 1, []).append(int(value))  # visible at the batch closing boundary
    return {second: tuple(values[:4]) for second, values in grouped.items()}


def _trend(history: list[tuple[int, float]], now: int) -> float:
    recent = [(t, value) for t, value in history if now - 600 < t <= now]
    if len(recent) < 6:
        return float("nan")
    times = np.asarray([item[0] for item in recent], dtype=float)
    values = np.asarray([item[1] for item in recent], dtype=float)
    centered = times - times.mean()
    return float(600.0 * (centered @ (values - values.mean())) / (centered @ centered))


def _subject_rows(sid: int, arrays: dict[str, np.ndarray], step_s: int, clean: bool):
    length = len(arrays["labels"])
    grouped = _beats_by_second(arrays, clean)
    hrv, tracker = RrHrv(), SequenceTracker()
    rmssd_history: list[tuple[int, float]] = []
    sdnn_history: list[tuple[int, float]] = []
    for second in range(1, length + 1):
        packet = _packet(second, grouped.get(second, ()))
        frame = tracker.accept(packet, rx_monotonic=second, rx_wall=second)
        if frame.arrival.value not in ("duplicate", "late"):
            hrv.add(frame)
        if second <= 300 or second % step_s:
            continue
        snapshot = hrv.compute(second, now_wall=second)
        usable = (snapshot.state in (HrvState.VALID, HrvState.DEGRADED)
                  and snapshot.quality.coverage >= 0.8 and snapshot.features is not None)
        rmssd = sdnn = pnn50 = float("nan")
        if usable:
            rmssd = float(snapshot.features.rmssd_ms)
            sdnn = float(snapshot.features.sdnn_ms)
            pnn50 = float(snapshot.features.pnn50)
            if np.isfinite(rmssd):
                rmssd_history.append((second, rmssd))
            if np.isfinite(sdnn):
                sdnn_history.append((second, sdnn))
        yield {
            "subject": sid, "t_s": second, "rmssd_ms": rmssd, "sdnn_ms": sdnn,
            "pnn50": pnn50, "rmssd_trend_10m": _trend(rmssd_history, second),
            "sdnn_trend_10m": _trend(sdnn_history, second),
            "hrv_coverage": float(snapshot.quality.coverage),
            "hrv_state": snapshot.state.value,
        }


def hrv_rows(
    streams: dict[int, dict[str, np.ndarray]], step_s: int = 10, clean: bool = False
) -> pd.DataFrame:
    """Replay each subject through the production RrHrv implementation."""
    if not isinstance(step_s, (int, np.integer)) or step_s <= 0:
        raise ValueError("step_s must be a positive integer")
    rows = (row for sid, arrays in streams.items()
            for row in _subject_rows(sid, arrays, step_s, clean))
    return pd.DataFrame.from_records(rows, columns=_ROW_COLUMNS)
