"""Build offline Garmin-like HR and RR streams from MPD-DF ECG."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import numpy as np

_TOOLS = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(_TOOLS.parent / "src"), str(_TOOLS)]

from dms_physiology.garmin_hrv import MAX_RR_MS, MIN_RR_MS  # noqa: E402
from dms_physiology.hr_stream import STALE_S  # noqa: E402


def smoothed_hr_1hz(
    peaks_s: np.ndarray, n_beats: int, n_sec: int
) -> tuple[np.ndarray, np.ndarray]:
    """Sample the latest beat's trailing valid-RR mean at each second's right endpoint."""
    if n_beats < 1:
        raise ValueError("n_beats must be positive")
    hr_int = np.zeros(n_sec, dtype=np.int16)
    hr_clean = np.full(n_sec, np.nan, dtype=np.float32)
    rr_ms = np.diff(peaks_s) * 1000
    valid = (rr_ms >= MIN_RR_MS) & (rr_ms <= MAX_RR_MS)
    if valid.sum() < n_beats:
        return hr_int, hr_clean

    windows = np.lib.stride_tricks.sliding_window_view(rr_ms[valid], n_beats)
    valid_count = np.r_[0, np.cumsum(valid)]
    sample_t = np.arange(1, n_sec + 1)
    latest = np.searchsorted(peaks_s, sample_t, side="right") - 1
    safe_latest = np.maximum(latest, 0)
    ready = (latest >= 0) & (valid_count[safe_latest] >= n_beats)
    ready &= sample_t - peaks_s[safe_latest] <= STALE_S
    bpm = 60000 / windows[valid_count[latest[ready]] - n_beats].mean(axis=1)
    hr_clean[ready] = bpm
    hr_int[ready] = np.rint(bpm).astype(np.int16)
    return hr_int, hr_clean


def bursty_keep_mask(
    n_sec: int, seed: int, drop: float = 0.5, mean_burst_s: float = 6.0
) -> np.ndarray:
    """Draw a stationary two-state mask with geometrically distributed dropped runs."""
    if not 0 <= drop <= 1 or not np.isfinite(mean_burst_s) or mean_burst_s < 1:
        raise ValueError("drop must be in [0, 1] and mean_burst_s must be finite and >= 1")
    if drop in (0, 1):
        return np.full(n_sec, drop == 0, dtype=bool)

    recover = 1 / mean_burst_s
    lose = drop * recover / (1 - drop)
    if lose > 1:
        raise ValueError("drop and mean_burst_s require a transition probability above 1")

    rng = np.random.default_rng(seed)
    keep = np.empty(n_sec, dtype=bool)
    kept = rng.random() >= drop
    for sec, draw in enumerate(rng.random(n_sec)):
        keep[sec] = kept
        kept = draw >= lose if kept else draw < recover
    return keep


def rr_stream(
    peaks_s: np.ndarray, keep: np.ndarray
) -> tuple[np.ndarray, np.ndarray, np.ndarray]:
    """Return intervals at their ending beats, with keep flags for floor-time batches."""
    peaks_s = np.asarray(peaks_s, dtype=np.float64)
    rr_t = peaks_s[1:]
    # Saturate long gaps so the required int16 encoding cannot wrap into a valid RR.
    rr_ms = np.clip(np.rint(np.diff(peaks_s) * 1000), 0, np.iinfo(np.int16).max)
    batch = np.floor(rr_t).astype(int)
    in_recording = (batch >= 0) & (batch < len(keep))
    rr_keep = np.zeros(len(batch), dtype=bool)
    rr_keep[in_recording] = keep[batch[in_recording]]
    return rr_t, rr_ms.astype(np.int16), rr_keep


def load_subject(data: Path, sid: int) -> tuple[np.ndarray, np.ndarray] | None:
    from mpddf_pilot import load_ecg, parse_annotation, per_second_labels, rpeaks

    edf = data / f"MPDDF_raw_{sid:02d}_PSG.edf"
    annotation = data / f"MPDDF_raw_{sid:02d}_Annotation.txt"
    missing = [path.name for path in (edf, annotation) if not path.is_file()]
    if missing:
        print(f"S{sid:02d}: skipped, missing {', '.join(missing)}", flush=True)
        return None
    ecg, fs, start = load_ecg(edf)
    times, ratings = parse_annotation(annotation)
    labels = per_second_labels(times, ratings, start, int(len(ecg) / fs))
    return rpeaks(ecg, fs), labels.astype(np.int8)


def main() -> None:
    from mpddf_pilot import parse_subjects

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data", required=True, type=Path)
    parser.add_argument("--subjects", default="1-50")
    parser.add_argument("--out-dir", required=True, type=Path)
    parser.add_argument("--n-beats", default="5,10")
    args = parser.parse_args()
    try:
        subjects = dict.fromkeys(parse_subjects(args.subjects))
        archives: dict[int, dict[str, np.ndarray]] = {
            int(value): {} for value in args.n_beats.split(",")
        }
        if min(archives) < 1 or not subjects:
            raise ValueError("expected subjects and positive beat counts")
    except ValueError as error:
        parser.error(str(error))

    included = []
    for sid in subjects:
        subject = load_subject(args.data, sid)
        if subject is None:
            continue
        peaks, labels = subject
        included.append(sid)
        n_sec = len(labels)
        rr_t, rr_ms, rr_keep = rr_stream(peaks, bursty_keep_mask(n_sec, 1000 + sid))
        prefix = f"s{sid:02d}_"
        coverage = []
        for n, archive in archives.items():
            hr, hr_clean = smoothed_hr_1hz(peaks, n, n_sec)
            archive.update({
                prefix + "hr": hr, prefix + "hr_clean": hr_clean, prefix + "labels": labels,
                prefix + "rr_t": rr_t, prefix + "rr_ms": rr_ms, prefix + "rr_keep": rr_keep,
            })
            coverage.append(f"HR N={n} {np.count_nonzero(hr) / max(n_sec, 1):.1%}")
        kept = np.count_nonzero(rr_keep) / max(len(rr_keep), 1)
        print(f"S{sid:02d}: {n_sec / 60:.1f} min, {', '.join(coverage)}, RR kept {kept:.1%}",
              flush=True)

    args.out_dir.mkdir(parents=True, exist_ok=True)
    for n, archive in archives.items():
        path = args.out_dir / f"mpddf_garmin_{n}.npz"
        np.savez_compressed(path, subjects=np.asarray(included, dtype=int), **archive)
        print(f"Wrote {path} ({path.stat().st_size:,} bytes)")


if __name__ == "__main__":
    main()
