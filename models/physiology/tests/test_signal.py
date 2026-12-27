from __future__ import annotations

import numpy as np

from dms_physiology.features import extract_features
from dms_physiology.signal import FloatRingBuffer, Interval, IntervalRejector, StreamingBandpass


def test_ring_buffer_keeps_latest_values_after_wrap() -> None:
    ring = FloatRingBuffer(4)
    ring.append(np.asarray([1, 2, 3], dtype=np.float32))
    ring.append(np.asarray([4, 5], dtype=np.float32))
    assert ring.latest().tolist() == [2.0, 3.0, 4.0, 5.0]


def test_streaming_filter_is_chunk_boundary_stable() -> None:
    samples = np.sin(np.linspace(0, 20, 1_000)).astype(np.float32)
    one_batch = StreamingBandpass(100).process(samples)
    chunked_filter = StreamingBandpass(100)
    chunked = np.concatenate(
        [chunked_filter.process(samples[:333]), chunked_filter.process(samples[333:])]
    )
    assert np.allclose(one_batch, chunked, atol=1e-5)


def test_interval_rejector_rejects_large_local_jump() -> None:
    rejector = IntervalRejector(100)
    intervals = rejector.process((0, 100, 200, 300, 400, 700))
    assert [item.valid for item in intervals] == [True, True, True, True, False]


def _peaks(durations_ms: list[int]) -> tuple[int, ...]:
    return tuple(int(v) for v in np.cumsum([0, *durations_ms]))


def test_interval_rejector_leaves_a_wrong_rhythm() -> None:
    # BIDMC record 39: beats missed at the start set the reference near 1450 ms, and every
    # correct 810 ms interval after that was rejected for the rest of the recording.
    intervals = IntervalRejector(1000).process(_peaks([1072, 1472, 1256, 1448, *[810] * 20]))
    assert [i.valid for i in intervals[4:]] == [False] * 4 + [True] * 16


def test_scattered_artifacts_do_not_move_the_reference() -> None:
    noise = [500, 1300, 420, 1700, 600, 1250, 450]  # rejected, but no rhythm of their own
    intervals = IntervalRejector(1000).process(_peaks([*[800] * 11, *noise, 800]))
    assert [i.valid for i in intervals[11:]] == [False] * 7 + [True]


def test_features_use_only_valid_intervals() -> None:
    snapshot = extract_features(
        (
            Interval(100, 1_000.0, True),
            Interval(200, 1_010.0, True),
            Interval(300, 990.0, True),
            Interval(400, 300.0, False),
        )
    )
    assert snapshot is not None
    assert snapshot.valid_interval_count == 3
    assert 59.0 < snapshot.mean_hr_bpm < 61.0
