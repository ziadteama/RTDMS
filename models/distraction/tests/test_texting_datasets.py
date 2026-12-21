"""Texting v3 public-dataset tools: DMD conversion, builder helpers, multi-source merge."""

from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from types import SimpleNamespace

import cv2
import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import texting_convert_dmd as dmd  # noqa: E402
import texting_convert_syndd as syn  # noqa: E402
from texting_build_dataset import (  # noqa: E402
    balance,
    box_dist,
    hand_classes,
    is_val,
    parse_map,
    side_hands,
    spread,
    wanted,
)
from texting_common import load_timeline, source_of, subject_of  # noqa: E402
from texting_test_crops import metrics  # noqa: E402
from texting_train import merge  # noqa: E402


def test_dmd_label_mapping():
    assert dmd.map_label("driver_actions/texting_right") == "texting_right"
    assert dmd.map_label("texting_left") == "texting_left"
    assert dmd.map_label("driver_actions/safe_drive") == "normal"
    assert dmd.map_label("phonecall_left") == "phone_call"
    assert dmd.map_label("driver_actions/reach_backseat") == "neg_reach_backseat"
    for skip in ("unclassified", "NAN", "--"):
        assert dmd.map_label(skip) is None


@pytest.mark.parametrize("root_key", ["openlabel", "vcd", None])
def test_dmd_actions_any_root_and_other_levels_ignored(root_key):
    body = {"actions": {
        "0": {"type": "driver_actions/safe_drive", "frame_intervals": [
            {"frame_start": 0, "frame_end": 29}, {"frame_start": 90, "frame_end": 119}]},
        "1": {"type": "driver_actions/texting_right",
              "frame_intervals": [{"frame_start": 30, "frame_end": 89}]},
        "2": {"type": "gaze_on_road/not_looking_road",
              "frame_intervals": [{"frame_start": 30, "frame_end": 89}]},
        "3": {"type": "looking_road", "frame_intervals": [{"frame_start": 0, "frame_end": 9}]},
    }}
    ann = {root_key: body} if root_key else body
    acts = dmd.read_actions(ann)
    assert [a[2].split("/")[-1] for a in acts] == ["safe_drive", "texting_right", "safe_drive"]
    tl = dmd.to_timeline(acts, 30.0, 0)
    assert tl == [{"start": 0.0, "end": 1.0, "label": "normal"},
                  {"start": 1.0, "end": 3.0, "label": "texting_right"},
                  {"start": 3.0, "end": 4.0, "label": "normal"}]
    shifted = dmd.to_timeline(acts, 30.0, -15)  # labels 0.5 s late -> move earlier
    assert shifted[1] == {"start": 0.5, "end": 2.5, "label": "texting_right"}


def test_dmd_adjacent_same_label_merges():
    acts = [(0, 9, "safe_drive"), (10, 19, "safe_drive"), (20, 29, "radio")]
    assert [s["label"] for s in dmd.to_timeline(acts, 10.0, 0)] == ["normal", "neg_radio"]


def test_dmd_end_to_end_writes_sidecar(tmp_path):
    sess = tmp_path / "gA" / "5" / "s1"
    sess.mkdir(parents=True)
    vid = sess / "gA_5_s1_x_rgb_body.mp4"
    w = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    for _ in range(10):
        w.write(np.zeros((48, 64, 3), np.uint8))
    w.release()
    (sess / "gA_5_s1_x_rgb_face.mp4").write_bytes(vid.read_bytes())
    ann = {"openlabel": {
        "streams": sync(body=15, hands=20),  # face started first; body 15 frames later
        "actions": {"0": {"type": "driver_actions/texting_left",
                          "frame_intervals": [{"frame_start": 15, "frame_end": 74}]}}}}
    (sess / "gA_5_s1_x_rgb_ann_distraction.json").write_text(json.dumps(ann))
    unlisted = tmp_path / "gA" / "2" / "s1"
    unlisted.mkdir(parents=True)
    (unlisted / "gA_2_s1_x_rgb_ann_distraction.json").write_text(json.dumps(ann))
    (unlisted / "gA_2_s1_x_rgb_body.mp4").write_bytes(vid.read_bytes())

    assert dmd.main([str(tmp_path), "--dry-run"]) == 0
    assert not vid.with_suffix(".json").exists()
    assert dmd.main([str(tmp_path)]) == 0
    side = json.loads(vid.with_suffix(".json").read_text())
    assert side["subject"] == "dmd_5" and side["source"] == "dmd"
    # mosaic frames 15..74 = body frames 0..59 = 0-2 s at 30 fps
    assert side["timeline"] == [{"start": 0.0, "end": 2.0, "label": "texting_left"}]
    assert side["sync_shift_frames"] == 15
    assert load_timeline(vid) == [(0.0, 2.0, "texting_left")]
    assert subject_of(vid) == "dmd_5" and source_of(vid) == "dmd"
    assert not (sess / "gA_5_s1_x_rgb_face.json").exists()  # body camera only
    assert (unlisted / "gA_2_s1_x_rgb_body.json").exists()  # every downloaded subject...
    (unlisted / "gA_2_s1_x_rgb_body.json").unlink()
    dmd.main([str(tmp_path), "--only-listed"])  # ...unless only the README's list is wanted
    assert not (unlisted / "gA_2_s1_x_rgb_body.json").exists()


def sync(body, hands):
    def cam(shift):
        return {"stream_properties": {"sync": {"frame_shift": shift}}}
    return {"face_camera": cam(0), "body_camera": cam(body), "hands_camera": cam(hands)}


@pytest.mark.parametrize("body,hands,want_body,want_face,want_hands", [
    (15, 20, 15, 0, 20),     # face first: body = mosaic - 15
    (-10, 5, 0, 10, 15),     # body first: body = mosaic, face = mosaic - 10 (DEx: + shift_bf)
    (-5, -12, 7, 12, 0),     # hands first: body = mosaic + shift_hb = mosaic - 7
])
def test_dmd_camera_shift_matches_dex_rule(body, hands, want_body, want_face, want_hands):
    ann = {"openlabel": {"streams": sync(body, hands)}}
    assert dmd.camera_shift(ann, "body") == want_body
    assert dmd.camera_shift(ann, "face") == want_face
    assert dmd.camera_shift(ann, "hands") == want_hands
    assert dmd.camera_shift({"openlabel": {}}, "body") is None


def test_dmd_never_overwrites_a_foreign_sidecar(tmp_path):
    vid = tmp_path / "7" / "s1" / "a_rgb_body.mp4"
    vid.parent.mkdir(parents=True)
    w = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    w.write(np.zeros((48, 64, 3), np.uint8))
    w.release()
    vid.with_suffix(".json").write_text('{"subject": "mine"}')
    ann = {"actions": {"0": {"type": "texting_right",
                             "frame_intervals": [{"frame_start": 0, "frame_end": 9}]}}}
    (vid.parent / "a_rgb_ann_distraction.json").write_text(json.dumps(ann))
    dmd.main([str(tmp_path)])
    assert json.loads(vid.with_suffix(".json").read_text()) == {"subject": "mine"}


def test_subject_regex_default_matches_dmd_layout():
    rx = re.compile(dmd.parse_args(["x"]).subject_regex)
    assert dmd.subject_id(Path("D:/dmd/gB/23/s4/a.json"), rx) == 23
    assert dmd.subject_id(Path("D:/dmd/a.json"), rx) is None


def test_parse_map_and_val_split():
    assert parse_map("c0=normal, c1=texting_right") == {"c0": "normal", "c1": "texting_right"}
    with pytest.raises(SystemExit):
        parse_map("c0")
    args = SimpleNamespace(val_subjects="dmd_33,dmd_36", val_frac=0.2)
    assert is_val("dmd_33", args) and not is_val("dmd_5", args)
    assert not is_val(None, args)  # images without a driver id always go to train


def test_balance_keeps_hard_negatives_and_cuts_plain_normals():
    rows = ([dict(split="train", cls="phone", label="texting_left")] * 10
            + [dict(split="train", cls="no_phone", label="neg_radio")] * 5
            + [dict(split="train", cls="no_phone", label="normal", i=i) for i in range(100)])
    keep = balance(rows, 2.0, 0)
    assert sum(r["label"] == "neg_radio" for r in keep) == 5
    assert sum(r["label"] == "normal" for r in keep) == 15  # 2 x 10 positives - 5 hard


def test_merge_prefixes_by_source(tmp_path):
    for src in ("dmd", "own"):
        d = tmp_path / src / "train" / "phone"
        d.mkdir(parents=True)
        cv2.imwrite(str(d / "a.png"), np.zeros((8, 8), np.uint8))
        (tmp_path / src / "review").mkdir()
        cv2.imwrite(str(tmp_path / src / "review" / "r.png"), np.zeros((8, 8), np.uint8))
    out = merge([tmp_path / "dmd", tmp_path / "own"], tmp_path / "merged")
    names = sorted(p.name for p in (out / "train" / "phone").iterdir())
    assert names == ["dmd_a.png", "own_a.png"]
    assert not (out / "review").exists()


def test_spread_takes_evenly_spaced_images_per_folder():
    a = [Path(f"d0/c1/{i:03d}.jpg") for i in range(75)]
    b = [Path(f"d1/c1/{i:03d}.jpg") for i in range(5)]
    out = spread(a + b, 25)
    picked = sorted(p for p in out if p.parts[0] == "d0")
    assert len(picked) == 25 and picked[0].name == "000.jpg" and picked[-1].name == "074.jpg"
    assert sum(p.parts[0] == "d1" for p in out) == 5  # fewer than n: all kept


def test_subject_filters():
    a = SimpleNamespace(only_subjects=None, skip_subjects="m_d04, m_d08")
    assert wanted("m_d01", a) and not wanted("m_d04", a) and wanted(None, a)
    b = SimpleNamespace(only_subjects="m_d04,m_d08", skip_subjects=None)
    assert wanted("m_d08", b) and not wanted("m_d01", b) and not wanted(None, b)


def test_crop_metrics():
    rows = [("phone", "t", 0.9), ("phone", "t", 0.4), ("no_phone", "n", 0.7),
            ("no_phone", "n", 0.1)]
    m = metrics(rows, 0.6)
    assert (m["tp"], m["fn"], m["fp"], m["tn"]) == (1, 1, 1, 1)
    assert m["precision"] == 0.5 and m["recall"] == 0.5 and m["accuracy"] == 0.5
    assert metrics([], 0.5)["accuracy"] is None


def test_hand_classes_uses_the_hand_the_label_names():
    a, b = np.array([0.0, 0.0]), np.array([100.0, 0.0])  # 2 face heights apart (fh 50)
    two = [("left", a), ("right", b)]
    assert hand_classes(two, "texting_right", 50, 0.8) == [None, "phone"]
    assert hand_classes(two, "texting_left", 50, 0.8) == ["phone", None]
    assert hand_classes(two, "texting_lap", 50, 0.8) == ["review", "review"]
    assert hand_classes(two, "neg_radio", 50, 0.8) == ["no_phone", "no_phone"]
    close = [("left", a), ("right", np.array([20.0, 0.0]))]
    assert hand_classes(close, "texting_right", 50, 0.8) == ["phone", "phone"]
    assert hand_classes([("left", a)], "texting_right", 50, 0.8) == ["phone"]


def test_side_hands_keeps_the_pose_side():
    from rtdms_distraction.texting import FaceFrame, TextingConfig
    cfg = TextingConfig()
    ff = FaceFrame(chin=np.array([300.0, 200.0]), mouth=np.array([300.0, 180.0]), fh=100.0,
                   center_x=300.0)
    kp = np.zeros((17, 3))
    kp[7] = (250, 300, 0.9)   # left elbow
    kp[9] = (250, 360, 0.9)   # left wrist, in the zone
    kp[10] = (900, 900, 0.9)  # right wrist, far outside
    sides = side_hands(kp, ff, cfg)
    assert [s for s, _ in sides] == ["left"]


def test_hand_classes_with_detected_phones_keeps_only_the_hand_at_the_phone():
    from rtdms_distraction.types import Box
    wheel, phone_hand = np.array([0.0, 0.0]), np.array([200.0, 0.0])
    hands = [("left", wheel), ("right", phone_hand)]
    phone = Box(210, -10, 240, 30)  # just right of the phone hand
    assert box_dist(phone_hand, phone) == 10
    assert box_dist(np.array([220.0, 0.0]), phone) == 0
    # the label says left, the detector says right: the detector wins
    assert hand_classes(hands, "texting_left", 50, 0.8, [phone], 0.5) == [None, "phone"]
    assert hand_classes(hands, "texting_left", 50, 0.8, [], 0.5) == [None, None]
    assert hand_classes(hands, "normal", 50, 0.8, [phone], 0.5) == ["no_phone", "no_phone"]


def test_balance_keeps_normals_even_when_hard_negatives_fill_the_ratio():
    rows = ([dict(split="train", cls="phone", label="texting_left")] * 10
            + [dict(split="train", cls="no_phone", label="neg_radio")] * 50
            + [dict(split="train", cls="no_phone", label="normal", i=i) for i in range(100)])
    keep = balance(rows, 2.0, 0)
    assert sum(r["label"] == "normal" for r in keep) == 10  # as many as the positives


def test_syndd_labels_and_timelines():
    from rtdms_distraction.datasets import Segment
    assert syn.map_label("phone_in_hand") == "texting"
    assert syn.map_label("phone_left_ear") == "phone_call"
    assert syn.map_label("neg_talking") == "neg_talking"
    assert syn.map_label("drinking") == "neg_drinking"
    v = Path("Rearview_user_id_1_5.MP4")
    segs = [Segment("syndd", "syndd_1", v, 9.0, 12.0, "neg_talking"),
            Segment("syndd", "syndd_1", v, 4.0, 9.0, "phone_in_hand"),
            Segment("syndd", "syndd_1", v, 3.0, 3.0, "normal")]  # empty: dropped
    driver, tl = syn.timelines(segs)[v]
    assert driver == "syndd_1"
    assert [(s["start"], s["label"]) for s in tl] == [(4.0, "texting"), (9.0, "neg_talking")]


def test_driveact_texting_labels(tmp_path):
    import texting_convert_driveact as da
    from texting_common import segment_timelines, write_sidecars

    from rtdms_distraction.datasets import driveact
    vid = tmp_path / "inner_mirror" / "inner_mirror" / "vp3" / "run1_x.ids_1.mp4"
    vid.parent.mkdir(parents=True)
    w = cv2.VideoWriter(str(vid), cv2.VideoWriter_fourcc(*"mp4v"), 30, (64, 48))
    for _ in range(300):
        w.write(np.zeros((48, 64, 3), np.uint8))
    w.release()
    ann = tmp_path / "ann" / "activities_3s" / "inner_mirror"
    ann.mkdir(parents=True)
    (ann / "midlevel.chunks_90.csv").write_text(
        "participant_id,file_id,annotation_id,frame_start,frame_end,activity,chunk_id\n"
        "3,vp3/run1_x.ids_1,0,0,89,interacting_with_phone,0\n"
        "3,vp3/run1_x.ids_1,0,90,179,interacting_with_phone,1\n"
        "3,vp3/run1_x.ids_1,1,180,239,reading_magazine,0\n"
        "3,vp3/run1_x.ids_1,2,240,299,fastening_seat_belt,0\n")
    segs = driveact(tmp_path / "ann", tmp_path / "inner_mirror", labels=da.TEXTING_LABELS)
    tls = segment_timelines(segs)
    subject, tl = tls[vid]
    assert subject == "da_3"
    assert [(s["start"], s["end"], s["label"]) for s in tl] == [(0.0, 6.0, "texting"),
                                                                 (6.0, 8.0, "neg_reading")]
    assert write_sidecars(tls, "driveact", False)[0] == 1
    assert json.loads(vid.with_suffix(".json").read_text())["source"] == "driveact"
