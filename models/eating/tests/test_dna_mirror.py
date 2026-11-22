import csv
import json
import logging
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from rtdms_eating.datasets import sources
from rtdms_eating.datasets.prepare_data import (
    DnaMirrorConfig,
    VideoJob,
    frame_requests,
    load_data_config,
    prepare,
)
from rtdms_eating.training.clips import DEFAULT_ENTER, Clip, load_clips, score_clips, sweep_clips

CONFIGS = Path(__file__).resolve().parents[1] / "configs"
SEARCHING = "looking_or_moving_around (e.g. searching)"
MAPPING = {"eating": "EATING", "drinking": "DRINKING", SEARCHING: "NORMAL", "entering_car": "SKIP"}


def _touch(root, split, activity, name):
    path = root / split / activity / name
    path.parent.mkdir(parents=True, exist_ok=True)
    path.touch()
    return path


@pytest.fixture
def clips_root(tmp_path, monkeypatch):
    root = tmp_path / "mixed2_clips_dataset"
    for activity in MAPPING:
        for index in range(4):
            _touch(root, "train", activity, f"inner_mirror{index}.mp4")
        _touch(root, "test", activity, "inner_mirror0.mp4")
        _touch(root, "test", activity, "kinect_ir1.mp4")
    _touch(tmp_path / "mixed_model", "train", "unknown", "inner_mirror0.mp4")

    def fps(path, fallback):
        assert path.name.startswith("inner_mirror")
        return 25

    monkeypatch.setattr(sources, "_video_fps", fps)
    monkeypatch.setattr(sources, "_video_frame_count", lambda path: 50)
    return root


def test_mirror_inventory_and_stratified_split(clips_root):
    inv, split = sources.dna_mirror_clips(clips_root, MAPPING, val_fraction=0.25, seed=42)
    assert sources.dna_mirror_clips(clips_root, MAPPING, val_fraction=0.25, seed=42) == (inv, split)
    assert len(inv.recordings) == len(inv.segments) == len(split) == 20
    assert len({rec.stem for rec in inv.recordings}) == 20
    counts = Counter()
    for rec, seg in zip(inv.recordings, inv.segments, strict=True):
        activity = rec.path.parent.name
        folder_split = rec.path.parent.parent.name
        index = rec.path.stem.removeprefix("inner_mirror")
        assert rec.driver_id == seg.driver_id == f"dnam_{folder_split}_{activity}_{index}"
        assert (rec.source, rec.modality, rec.fps) == ("dna_mirror", "nir", 25)
        assert (seg.start_s, seg.end_s, seg.kind) == (0, 2, "run")
        assert (seg.source_label, seg.label) == (activity, MAPPING[activity])
        assert (split[rec.driver_id] == "test") == (folder_split == "test")
        counts[split[rec.driver_id], seg.label] += 1
    assert all(
        counts["val", label] == 1 and counts["train", label] == 3 for label in MAPPING.values()
    )
    assert "looking_or_moving_around_e_g_searching_inner_mirror1" in {
        rec.stem for rec in inv.recordings
    }


def test_unknown_mirror_activity(clips_root):
    (clips_root / "train" / "unknown").mkdir()
    with pytest.raises(ValueError, match="Unknown Drive&Act activity 'unknown'"):
        sources.dna_mirror_clips(clips_root, MAPPING)


def test_skip_mirror_frames_stay_in_eval_streams(clips_root, tmp_path):
    inv, split = sources.dna_mirror_clips(clips_root, MAPPING)
    cfg = load_data_config(CONFIGS / "data_v5_mirror.yaml")
    assert isinstance(cfg, DnaMirrorConfig)
    rec, seg = next(
        (rec, seg)
        for rec, seg in zip(inv.recordings, inv.segments, strict=True)
        if seg.label == "SKIP" and split[rec.driver_id] == "val"
    )
    job = VideoJob(rec, (seg,), "val", ("frames", "streams"), tmp_path, cfg.roi, 10, 10, 0, 95)
    assert list(frame_requests(job, "frames", 50, 25)) == []
    stream = list(frame_requests(job, "streams", 50, 25))
    assert len(stream) == 20
    assert all(label == seg for _, label in stream)


def test_mirror_config_and_segment_manifest(clips_root, tmp_path):
    cfg = load_data_config(CONFIGS / "data_v5_mirror.yaml")
    assert isinstance(cfg, DnaMirrorConfig)
    assert cfg.mapping == load_data_config(CONFIGS / "data_v4_dna.yaml").mapping
    assert cfg.roi.box == (0.42, 0.02, 0.92, 0.65)
    assert cfg.roi.square and cfg.roi.margin == 0
    assert cfg.face_roi is cfg.nir_weights is None
    assert (cfg.seed, cfg.val_fraction, cfg.eof_tolerance_s) == (42, 0.15, 0.5)
    assert cfg.sample_fps_train == cfg.sample_fps_eval == 10
    out = tmp_path / "out"
    cfg = replace(cfg, clips_root=clips_root, out_root=out)
    prepare(cfg, logging.getLogger(__name__), only="segments")
    with (out / "segments.csv").open(newline="", encoding="utf-8") as file:
        rows = list(csv.DictReader(file))
    assert len(rows) == 20
    assert {row["kind"] for row in rows} == {"run"}
    assert {row["label"] for row in rows} == {"NORMAL", "EATING", "DRINKING", "SKIP"}
    split_report = json.loads((out / "dna_mirror_split.json").read_text(encoding="utf-8"))
    assert all(split_report["clip_groups"][row["driver"]] == row["split"] for row in rows)


def test_clip_scores_and_sweep(tmp_path):
    segments = tmp_path / "segments.csv"
    probs = tmp_path / "probs.csv"
    segments.write_text(
        "split,source,video,kind,label,source_label\n"
        "val,dna_mirror,e,run,EATING,eating\n"
        "val,dna_mirror,d,run,DRINKING,drinking\n"
        "val,dna_mirror,n1,run,NORMAL,opening_bottle\n"
        "val,dna_mirror,n2,run,NORMAL,opening_bottle\n"
        "val,dna_mirror,n3,run,NORMAL,writing\n"
        "val,dna_mirror,s,run,SKIP,entering_car\n"
        "val,dna_mirror,m,run,NORMAL,writing\n"
        "test,dna_mirror,x,run,NORMAL,writing\n",
        encoding="utf-8",
    )
    probs.write_text(
        "split,source,video,p_NORMAL,p_EATING,p_DRINKING\n"
        "val,dna_mirror,e,0.05,0.95,0\n"
        "val,dna_mirror,e,0,0.55,0.45\n"
        "test,dna_mirror,e,1,0,0\n"
        "val,d,d,1,0,0\n"
        "val,dna_mirror,d,0.2,0.05,0.75\n"
        "val,dna_mirror,n1,0.1,0.15,0.75\n"
        "val,dna_mirror,n2,0.25,0.72,0.03\n"
        "val,dna_mirror,n3,0.9,0,0.1\n"
        "val,dna_mirror,s,0,1,0\n",
        encoding="utf-8",
    )
    clips, missing = load_clips(probs, segments, "val", "dna_mirror")
    assert missing == ["m"]
    report = score_clips(clips, DEFAULT_ENTER)
    assert report["recall"]["EATING"] == {"caught": 1, "total": 1, "pct": 100}
    assert report["recall"]["DRINKING"]["caught"] == 1
    assert report["confusion"]["NORMAL"] == {"NORMAL": 1, "EATING": 1, "DRINKING": 1}
    assert report["normal_false_flags"]["DRINKING"]["pct"] == pytest.approx(100 / 3)
    assert report["normal_false_flags_by_source_label"]["opening_bottle"] == {
        "total": 2,
        "EATING": 1,
        "DRINKING": 1,
    }
    grid = {"EATING": [0.7, 0.73, 0.8], "DRINKING": [0.5, 0.8]}
    best = sweep_clips(clips, grid, 0)["best"]
    assert best["EATING"]["enter"] == 0.73
    assert best["EATING"]["caught"] == 1
    assert best["DRINKING"]["enter"] == 0.8
    assert best["DRINKING"]["caught"] == 0


def test_equal_clip_probabilities_use_first_qualifying_threshold():
    clip = Clip("DRINKING", "drinking", 0.5, 0.5)
    assert clip.predict(DEFAULT_ENTER) == "DRINKING"
    assert clip.predict({**DEFAULT_ENTER, "EATING": 0.5}) == "EATING"
