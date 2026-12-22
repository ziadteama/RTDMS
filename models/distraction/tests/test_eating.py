"""Bite signals: hand-to-mouth features, moment tracking, the time grid and the crop."""

import numpy as np
import pytest

from rtdms_distraction import eating
from rtdms_distraction.eating import FEATURES, STEP_S, STEPS, BiteTracker, crop, features

W = 640
MOUTH = np.array([300.0, 200.0])
FH = 100.0
RATES = [0.1, 0.15]  # 10 / s and 6.7 / s


def pose(left=None, right=None, elbow_off=(0.0, 0.0), shoulders=True) -> np.ndarray:
    """COCO keypoints. left / right = wrist position; elbow = wrist + elbow_off."""
    kp = np.zeros((17, 3))
    if shoulders:
        kp[5] = (380, 330, 0.9)
        kp[6] = (240, 320, 0.9)
    for elbow, wrist, pos in ((7, 9, left), (8, 10, right)):
        if pos is not None:
            kp[wrist] = (*pos, 0.9)
            kp[elbow] = (pos[0] + elbow_off[0], pos[1] + elbow_off[1], 0.9)
    return kp


def mesh() -> np.ndarray:
    lm = np.zeros((468, 2))
    for i, p in {1: (310, 175), 13: (300, 196), 14: (300, 206), 33: (270, 150), 263: (335, 152),
                 61: (280, 201), 291: (322, 199), 152: (302, 240), 234: (250, 170),
                 454: (355, 172)}.items():
        lm[i] = p
    return lm


def col(row: np.ndarray, name: str) -> float:
    return float(row[FEATURES.index(name)])


# --- features ---------------------------------------------------------------

def test_hand_point_extends_the_forearm() -> None:
    kp = pose(left=(400, 300), elbow_off=(40, 100))
    row, d = features(MOUTH, FH, None, kp)
    hand = np.array([400, 300]) + 0.35 * np.array([-40, -100])
    rel = (hand - MOUTH) / FH
    assert d == pytest.approx(np.hypot(*rel))
    assert abs(col(row, "near_x")) == pytest.approx(abs(rel[0]))
    assert col(row, "near_y") == pytest.approx(rel[1])
    assert col(row, "near_ok") == 1 and col(row, "far_ok") == 0


@pytest.mark.parametrize("swap", [False, True])
def test_nearer_hand_wins(swap: bool) -> None:
    near, far = (320, 210), (500, 400)
    kp = pose(left=far, right=near) if swap else pose(left=near, right=far)
    row, d = features(MOUTH, FH, None, kp)
    assert d == pytest.approx(np.hypot(0.2, 0.1))
    assert col(row, "near_d") == pytest.approx(d)
    assert col(row, "far_d") == pytest.approx(np.hypot(2.0, 2.0))
    assert col(row, "far_ok") == 1


def test_low_confidence_hand_is_ignored() -> None:
    kp = pose(left=(300, 200), right=(500, 200))
    kp[9, 2] = 0.29
    row, d = features(MOUTH, FH, None, kp)
    assert d == pytest.approx(2.0)
    assert col(row, "far_ok") == 0
    kp[10, 2] = 0.29
    row, d = features(MOUTH, FH, None, kp)
    assert d == np.inf and col(row, "near_ok") == 0


def test_no_pose_and_no_mesh() -> None:
    row, d = features(MOUTH, FH, None, None)
    assert d == np.inf
    assert row.shape == (len(FEATURES),) and not row.any()


def test_values_are_clipped() -> None:
    kp = pose(left=(5000, -5000), right=(-9000, 9000), elbow_off=(-3000, 3000))
    kp[5, :2] = kp[6, :2] = (-9000, 9000)
    row, _ = features(MOUTH, 10.0, mesh() * 50, kp)
    assert np.all(np.abs(row) <= 4)
    assert col(row, "near_d") == 4


@pytest.mark.parametrize("index", [(9, 0), (9, 1), (9, 2), (7, 0), (7, 2), (5, 0), (5, 2)])
def test_nan_keypoint_gives_no_nan(index: tuple[int, int]) -> None:
    kp = pose(left=(320, 260), elbow_off=(30, 90))
    kp[index] = np.nan
    row, d = features(MOUTH, FH, mesh(), kp)
    assert np.isfinite(row).all()
    assert not np.isnan(d)


def test_nan_mesh_gives_no_nan() -> None:
    row, d = features(MOUTH, FH, np.full((468, 2), np.nan), pose(left=(320, 260)))
    assert np.isfinite(row).all() and not np.isnan(d)


def test_nan_hand_does_not_beat_a_real_hand() -> None:
    kp = pose(left=(320, 210), right=(330, 220))
    kp[9, :2] = np.nan  # first in the list, confidence still high
    row, d = features(MOUTH, FH, None, kp)
    assert d == pytest.approx(np.hypot(0.3, 0.2))
    assert col(row, "far_ok") == 0


def test_nan_confidence_hand_is_ignored() -> None:
    kp = pose(left=(300, 200))
    kp[9, 2] = np.nan
    assert features(MOUTH, FH, None, kp)[1] == np.inf


def mirrored(kp: np.ndarray, lm: np.ndarray):
    k, m = kp.copy(), lm.copy()
    k[:, 0] = W - k[:, 0]
    for a, b in ((5, 6), (7, 8), (9, 10)):
        k[[a, b]] = k[[b, a]]
    m[:, 0] = W - m[:, 0]
    return np.array([W - MOUTH[0], MOUTH[1]]), m, k


@pytest.mark.parametrize("hands", [
    dict(left=(380, 260), elbow_off=(60, 90)),
    dict(right=(230, 250), elbow_off=(-60, 90)),
    dict(left=(330, 220), right=(150, 380), elbow_off=(20, 80)),
    dict(),  # no hand in view: head turn must still mirror
], ids=["left", "right", "both", "none"])
def test_mirrored_scene_gives_the_same_row(hands: dict) -> None:
    kp, lm = pose(**hands), mesh()
    row, d = features(MOUTH, FH, lm, kp)
    mouth2, lm2, kp2 = mirrored(kp, lm)
    row2, d2 = features(mouth2, FH, lm2, kp2)
    np.testing.assert_allclose(row2, row, atol=1e-5)
    assert d2 == pytest.approx(d)


# --- BiteTracker.step -------------------------------------------------------

AT = pose(left=(300, 200))
AWAY = pose(left=(600, 450))


def run(dt: float, spans, seconds: float, tracker: BiteTracker | None = None) -> list[float]:
    """Feed samples with the hand at the mouth inside each [a, b) span; return trigger times."""
    tracker = tracker or BiteTracker()
    out = []
    for i in range(round(seconds / dt)):
        t = i * dt
        at = any(a - 1e-6 <= t < b - 1e-6 for a, b in spans)
        if tracker.step(t, MOUTH, FH, None, AT if at else AWAY):
            out.append(t)
    return out


def last_near(dt: float, end: float) -> float:
    return (np.ceil(end / dt - 1e-6) - 1) * dt


@pytest.mark.parametrize("dt", RATES)
def test_never_due_without_a_hand(dt: float) -> None:
    assert run(dt, [], 20) == []


@pytest.mark.parametrize("dt", RATES)
def test_single_hit_never_triggers(dt: float) -> None:
    assert run(dt, [(3.0, 3.0 + dt)], 10) == []
    assert run(dt, [(3.0, 3.0 + dt), (6.0, 6.0 + dt)], 10) == []


@pytest.mark.parametrize("dt", RATES)
@pytest.mark.parametrize("length", [0.3, 0.6, 1.0])
def test_short_moment_triggers_once_after_the_hand_leaves(dt: float, length: float) -> None:
    due = run(dt, [(3.0, 3.0 + length)], 12)
    assert len(due) == 1
    delay = due[0] - last_near(dt, 3.0 + length)
    assert 0.6 - 1e-6 <= delay <= 0.6 + dt + 1e-6


@pytest.mark.parametrize("dt", RATES)
def test_staying_hand_repeats(dt: float) -> None:
    due = run(dt, [(1.0, 11.0)], 11)
    assert len(due) >= 5
    first_near = np.ceil(1.0 / dt - 1e-6) * dt
    assert due[0] - first_near == pytest.approx(1.5, abs=dt + 1e-6)
    np.testing.assert_allclose(np.diff(due), 1.5, atol=dt + 1e-6)


@pytest.mark.parametrize("dt", RATES)
def test_two_moments_trigger_separately(dt: float) -> None:
    due = run(dt, [(2.0, 3.0), (5.0, 6.0)], 10)
    assert len(due) == 2
    assert 3.0 < due[0] < 5.0 < 6.0 < due[1]


@pytest.mark.parametrize("mouth, fh", [(None, FH), (MOUTH, 0), (MOUTH, 0.0), (MOUTH, None),
                                       (None, None), (MOUTH, np.nan)])
def test_missing_face_never_triggers(mouth, fh) -> None:
    tracker = BiteTracker()
    assert not any(tracker.step(i * 0.1, mouth, fh, None, AT) for i in range(100))
    x, _ = tracker.window()
    assert not x.any()


@pytest.mark.parametrize("dt", RATES)
def test_memory_stays_bounded_for_an_hour(dt: float) -> None:
    tracker = BiteTracker()
    longest = 0
    for i in range(round(3600 / dt)):
        tracker.step(i * dt, MOUTH, FH, None, AT if i % 200 < 10 else AWAY, extra=i)
        longest = max(longest, len(tracker.rows))
    assert longest <= (eating.WINDOW_S + STEP_S) / dt + 2


# --- BiteTracker.window -----------------------------------------------------

def feed(dt: float, seconds: float, start: float = 0.0) -> BiteTracker:
    """Each sample's near_y encodes its age from start, so rows can be matched to extras."""
    tracker = BiteTracker()
    for i in range(round(seconds / dt) + 1):
        t = start + i * dt
        tracker.step(t, MOUTH, FH, None, pose(left=(300, 200 + (i * dt) * 10)), extra=t)
    return tracker


@pytest.mark.parametrize("dt", RATES)
def test_window_grid_rows_and_extras(dt: float) -> None:
    tracker = feed(dt, 9.0)
    newest = tracker.rows[-1][0]
    x, extras = tracker.window()
    assert x.shape == (STEPS, len(FEATURES)) and len(extras) == STEPS
    assert extras[-1] == newest
    for k, (row, t) in enumerate(zip(x, extras, strict=True)):
        nominal = newest - STEP_S * (STEPS - 1 - k)
        assert abs(t - nominal) <= dt / 2 + 1e-6
        assert col(row, "near_y") == pytest.approx(min(t * 0.1, 4), abs=1e-5)


def test_window_is_zero_before_the_history_starts() -> None:
    x, extras = feed(0.1, 1.0, start=10.0).window()  # samples 10.0 .. 11.0
    grid = 11.0 - STEP_S * np.arange(STEPS - 1, -1, -1)
    before = grid < 10.0 - 1e-6
    assert not x[before].any()
    assert [e for e, b in zip(extras, before, strict=True) if b] == [None] * int(before.sum())
    assert all(e is not None for e, b in zip(extras, before, strict=True) if not b)


# --- frame_steps and crop ---------------------------------------------------

def test_frame_steps() -> None:
    steps = eating.frame_steps()
    assert len(steps) == 8 and steps[-1] == 19
    assert steps[0] >= 0 and np.all(np.diff(steps) > 0)
    assert np.issubdtype(steps.dtype, np.integer)


@pytest.mark.parametrize("mouth", [(320, 240), (0, 0), (639, 479), (639, 0), (0, 479),
                                   (-1000, 240), (2000, 240), (320, -1000), (320, 2000),
                                   (-181, -200), (821, 700)])
@pytest.mark.parametrize("fh", [2.0, 100.0, 400.0])
def test_crop_shape_anywhere(mouth, fh: float) -> None:
    gray = np.random.default_rng(0).integers(0, 256, (480, 640), np.uint8)
    out = crop(gray, mouth, fh)
    assert out.shape == (128, 128) and out.dtype == np.uint8


def test_crop_flat_grey() -> None:
    with np.errstate(all="raise"):
        out = crop(np.full((480, 640), 90, np.uint8), (320, 240), 100.0)
    assert out.shape == (128, 128) and np.all(out == 90)


def test_crop_stretches_contrast() -> None:
    gray = np.full((480, 640), 100, np.uint8)
    gray[:, 320:] = 140
    out = crop(gray, (320, 240), 100.0)
    assert out.min() == 0 and out.max() == 255
