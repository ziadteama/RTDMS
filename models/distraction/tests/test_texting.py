"""Texting v3: hand geometry, crop, look-down baseline, temporal rule, detector wiring."""

from __future__ import annotations

import numpy as np
import pytest
from helpers import make_face

from rtdms_distraction.texting import (
    NO_FACE,
    NO_HANDS,
    OK,
    WARMING_UP,
    FaceFrame,
    HeadBaseline,
    PoseSampler,
    TextingConfig,
    TextingDetector,
    TextingLogic,
    hand_crop,
    hand_points,
    in_texting_zone,
    load_texting_config,
    zone_hands,
)

CFG = TextingConfig()


def kpts(left=None, right=None, elbow_drop=60.0, conf=0.9):
    """Pose with the person's left / right wrist at the given view points (None = unseen);
    each elbow sits `elbow_drop` px below-outside its wrist's forearm direction."""
    k = np.zeros((17, 3))
    for (elbow, wrist), p in (((7, 9), left), ((8, 10), right)):
        if p is None:
            continue
        k[wrist] = (p[0], p[1], conf)
        k[elbow] = (p[0], p[1] + elbow_drop, conf)
    return k


def face_frame(cx=320.0, cy=200.0, fw=100.0):
    return FaceFrame.from_landmarks(make_face(cx, cy, fw).landmarks)


# ------------------------------------------------------------------ geometry


def test_hand_point_is_past_the_wrist_along_the_forearm():
    k = kpts(left=(300, 400))  # elbow straight below -> hand points further up
    (h,) = hand_points(k, CFG)
    assert h[0] == pytest.approx(300)
    assert h[1] == pytest.approx(400 - CFG.hand_extend * 60)


def test_low_confidence_wrist_is_ignored_and_missing_elbow_keeps_the_wrist():
    k = kpts(left=(300, 400), right=(350, 400))
    k[10, 2] = 0.1  # right wrist unseen
    k[7, 2] = 0.1   # left elbow unseen
    (h,) = hand_points(k, CFG)
    assert tuple(h) == (300, 400)
    assert hand_points(None, CFG) == []


def test_zone_lap_hand_counts_but_mouth_ear_and_far_side_do_not():
    f = face_frame()
    fh = f.fh
    lap = np.array([f.center_x, f.chin[1] + 1.5 * fh])
    at_mouth = f.mouth + np.array([0, 0.3 * fh])  # sipping height: too close to the mouth
    above_chin = np.array([f.center_x + 0.8 * fh, f.chin[1] - 0.5 * fh])  # ear / cheek
    far_side = np.array([f.center_x + 3 * fh, f.chin[1] + 1.5 * fh])  # passenger side
    too_low = np.array([f.center_x, f.chin[1] + 6 * fh])
    assert in_texting_zone(lap, f, CFG)
    for p in (at_mouth, above_chin, far_side, too_low):
        assert not in_texting_zone(p, f, CFG)


def test_zone_hands_without_face_reports_hands_seen_but_none_in_zone():
    k = kpts(left=(300, 500), right=(340, 500))
    assert zone_hands(k, None, CFG) == ([], 2)
    hands, n = zone_hands(k, face_frame(), CFG)
    assert n == 2 and len(hands) == 2


def test_face_frame_rejects_degenerate_face():
    lm = np.zeros((478, 2))
    assert FaceFrame.from_landmarks(lm) is None


# ------------------------------------------------------------------ crop


def test_hand_crop_shape_and_edge_padding():
    img = np.tile(np.arange(200, dtype=np.uint8), (150, 1))
    c = hand_crop(img, np.array([5.0, 5.0]), 60.0, CFG)  # mostly outside the image
    assert c.shape == (CFG.crop_px, CFG.crop_px) and c.dtype == np.uint8
    c2 = hand_crop(img, np.array([100.0, 75.0]), 60.0, CFG)
    assert c2.shape == (CFG.crop_px, CFG.crop_px)
    assert c2[:, -1].mean() > c2[:, 0].mean()  # gradient survives (stretched)


def test_hand_crop_flat_image_is_not_stretched():
    img = np.full((100, 100), 77, np.uint8)
    assert (hand_crop(img, np.array([50.0, 50.0]), 30.0, CFG) == 77).all()


# ------------------------------------------------------------------ baseline / look-down


def test_baseline_needs_time_and_samples_then_judges_relative_pitch():
    b = HeadBaseline(TextingConfig(baseline_s=2.0, baseline_min=5))
    for i in range(10):
        b.update(i * 0.1, 5.0, 0.1)
        assert b.looking_down(30.0, None) is None  # not ready within 2 s
    for i in range(10, 30):
        b.update(i * 0.1, 5.0, 0.1)
    assert b.ready and b.pitch == 5.0
    assert b.looking_down(5.0 + 12.0, None) is True
    assert b.looking_down(5.0 + 5.0, 0.1) is False
    assert b.looking_down(None, 0.1 + 0.25) is True  # gaze alone (blendshape)
    assert b.looking_down(None, 0.1 + 0.12, "iris") is True
    assert b.looking_down(None, None) is None


# ------------------------------------------------------------------ temporal rule


def run(logic, t0, t1, look, phone_p, fps=15, pose_every=2):
    out, onset = None, None
    for i, t in enumerate(np.arange(t0, t1, 1 / fps)):
        ran = i % pose_every == 0
        out = logic.update(float(t), look, phone_p if ran else None, ran)
        if out["onset"]:
            onset = {**out, "t_onset": float(t)}
    return out, onset


def test_texting_turns_on_within_about_a_second_and_off_after_the_phone_goes():
    lg = TextingLogic(CFG)
    out, onset = run(lg, 0.0, 3.0, True, 0.9)
    assert out["texting"] is True and onset is not None and onset["t_onset"] <= 1.2
    out, _ = run(lg, 3.0, 5.0, True, 0.05)
    assert out["texting"] is False


def test_phone_in_hand_without_looking_down_is_not_texting():
    lg = TextingLogic(CFG)
    out, _ = run(lg, 0.0, 4.0, False, 0.95)
    assert out["texting"] is False and out["phone_frac"] == 1.0 and out["score"] == 0.0


def test_look_requirement_can_be_switched_off():
    lg = TextingLogic(TextingConfig(look_frac=0.0))
    out, _ = run(lg, 0.0, 3.0, False, 0.95)
    assert out["texting"] is True


def test_looking_down_with_empty_hands_is_not_texting():
    lg = TextingLogic(CFG)
    out, _ = run(lg, 0.0, 4.0, True, 0.1)
    assert out["texting"] is False


def test_no_samples_gives_none_not_a_guess_and_a_gap_clears_history():
    lg = TextingLogic(CFG)
    out = lg.update(0.0, None, None, False)
    assert out["texting"] is None and out["score"] is None
    run(lg, 0.0, 3.0, True, 0.9)
    assert lg.on
    out = lg.update(5.0, None, None, True)  # 2 s with nothing seen
    assert out["texting"] is None and not lg.on


def test_refractory_one_long_episode_is_one_onset():
    lg = TextingLogic(CFG)
    onsets = 0
    for t in np.arange(0.0, 20.0, 1 / 15):
        onsets += lg.update(float(t), True, 0.9, True)["onset"]
    assert onsets == 1


# ------------------------------------------------------------------ detector wiring


def test_detector_end_to_end_with_fake_classifier():
    cfg = TextingConfig(baseline_s=1.0, baseline_min=5)
    calls = []

    def clf(crop):
        calls.append(crop.shape)
        return 0.9

    d = TextingDetector(cfg, clf)
    gray = np.random.default_rng(0).integers(0, 255, (480, 640), dtype=np.uint8)
    upright = make_face(320, 200, 100, pitch=0.0)
    f = FaceFrame.from_landmarks(upright.landmarks)
    k = kpts(left=(f.center_x - 20, f.chin[1] + 1.5 * f.fh),
             right=(f.center_x + 20, f.chin[1] + 1.5 * f.fh))
    t, out = 0.0, None
    for i in range(int(1.5 * 15)):  # baseline: upright, hands down
        t = i / 15
        out = d.feed(t, gray, upright, None, False)
    assert out["quality"] in (WARMING_UP, OK, "unavailable")
    down = make_face(320, 200, 100, pitch=25.0)
    for i in range(int(3 * 15)):
        t += 1 / 15
        out = d.feed(t, gray, down, k, i % 2 == 0)
    assert out["texting"] is True and out["quality"] == OK
    assert calls and calls[0] == (cfg.crop_px, cfg.crop_px)
    assert out["hands_in_zone"] in (2, None)

    out = d.feed(t + 1 / 15, gray, None, None, True)
    assert out["look_down"] is None


def test_detector_quality_labels():
    d = TextingDetector(TextingConfig(), lambda c: 0.0)
    gray = np.zeros((480, 640), np.uint8)
    assert d.feed(0.0, gray, None, None, False)["quality"] == NO_FACE
    out = d.feed(0.1, gray, make_face(320, 200, 100), None, True)
    assert out["quality"] in (NO_HANDS, WARMING_UP)
    d2 = TextingDetector(TextingConfig(look_frac=0.0), lambda c: 0.0)
    assert d2.feed(0.1, gray, make_face(320, 200, 100), None, True)["quality"] == NO_HANDS


def test_pose_sampler_rate_limits():
    n = []

    def est(gray, fc):
        n.append(1)
        return np.zeros((17, 3))

    s = PoseSampler(est, 0.15)
    ran = [s.sample(t, None, None)[1] for t in np.arange(0, 1.0, 1 / 30)]
    assert sum(ran) == len(n) and 6 <= len(n) <= 8


def test_config_file_loads_and_rejects_unknown_keys(tmp_path):
    cfg = load_texting_config()
    assert cfg.p_phone == TextingConfig().p_phone
    bad = tmp_path / "t.yaml"
    bad.write_text("p_phon: 0.5\n")
    with pytest.raises(ValueError):
        load_texting_config(bad)
