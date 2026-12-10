"""Texting v3 evaluation: labels, segment scoring and false-alarm counting on synthetic caches."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from texting_common import has_phone, is_texting, label_at, load_timeline  # noqa: E402
from texting_eval import score  # noqa: E402

from rtdms_distraction.texting import TextingConfig  # noqa: E402

TL = [(0.0, 10.0, "normal"), (10.0, 20.0, "texting_lap"), (20.0, 30.0, "phone_hold_no_look"),
      (30.0, 40.0, "neg_hands_lap")]


def cache(fn, fps=15):
    """One record whose per-frame (look, phone_p) come from fn(t); pose on every 2nd frame."""
    obs = []
    for i in range(int(40 * fps)):
        t = i / fps
        look, p = fn(t)
        ran = i % 2 == 0
        obs.append((t, look, p if ran else None, ran))
    return {"video": "v.mp4", "subject": "S1", "timeline": TL, "obs": obs}


def test_labels():
    assert is_texting("texting_lap") and not is_texting("phone_hold_no_look")
    assert has_phone("phone_hold_no_look") and has_phone("texting_one_hand")
    assert not has_phone("phone_call") and not has_phone("neg_holder_tap")
    assert label_at(TL, 10.5, 1.0) is None and label_at(TL, 12.0, 1.0) == "texting_lap"
    assert label_at(TL, 45.0, 0.0) is None


def test_perfect_signals_catch_texting_with_no_false_alarms():
    r = score([cache(lambda t: (10 <= t < 20, 0.9 if 10 <= t < 30 else 0.05))],
              TextingConfig(), 1.5)
    assert r["recall"] == 1.0 and r["fa"] == 0
    assert r["latency_med"] is not None and r["latency_med"] < 1.5


def test_phone_held_without_looking_is_a_false_alarm_only_when_look_is_off():
    rec = cache(lambda t: (False if t >= 20 else 10 <= t < 20, 0.9 if 10 <= t < 30 else 0.05))
    assert score([rec], TextingConfig(), 1.5)["fa"] == 0
    r = score([rec], TextingConfig(look_frac=0.0, refractory_s=0.0), 1.5)
    # the alert from texting continues into phone_hold: an episode, not a new onset
    assert r["fa"] == 0
    rec2 = cache(lambda t: (False, 0.9 if 22 <= t < 30 else 0.05))
    r2 = score([rec2], TextingConfig(look_frac=0.0), 1.5)
    assert r2["fa"] == 1 and r2["fa_by"] == {"phone_hold_no_look": 1}
    assert r2["fa_h"] == 1 / (30 / 3600)


def test_timeline_from_labels_csv(tmp_path):
    v = tmp_path / "S9_clip.mp4"
    v.write_bytes(b"")
    (tmp_path / "S9_clip.labels.csv").write_text("start,end,label\n0,5,normal\n5,9,texting_lap\n")
    assert load_timeline(v) == [(0.0, 5.0, "normal"), (5.0, 9.0, "texting_lap")]
