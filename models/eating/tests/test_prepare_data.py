"""Verify split assignment, sampling, manifests and sequential extraction."""

import json
import logging
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from rtdms_eating.datasets import prepare_data
from rtdms_eating.datasets.prepare_data import (
    FRAME_FIELDS,
    VideoJob,
    assign_splits,
    covering_segment,
    extract_video,
    frame_requests,
    load_data_config,
    prepare,
    read_csv,
    sample_times,
    write_csv,
)
from rtdms_eating.datasets.preprocessing import RoiConfig
from rtdms_eating.datasets.sources import Inventory, Recording, Segment


def job_for(root: Path) -> VideoJob:
    video = root / "rear.avi"
    recording = Recording("syndd", "syndd_1", video, "mono_daylight")
    segment = Segment(
        "syndd", "syndd_1", video, 0.4, 1.6, "Class 4", "EATING", "1", "mono_daylight"
    )
    return VideoJob(
        recording,
        (segment,),
        "val",
        ("frames", "streams"),
        root / "output",
        RoiConfig("static", (0.30, 0.10, 0.95, 1.0)),
        5,
        10,
        0.5,
        95,
    )


def test_defaults() -> None:
    root = Path(__file__).resolve().parents[1]
    cfg = load_data_config(root / "configs" / "data.yaml")
    assert cfg.split_file == root.parent / "distraction" / "action_v1" / "ir_split.json"
    assert cfg.syndd_roi.box == (0.30, 0.10, 0.95, 1.0)
    assert cfg.dad_fps == 45
    assert cfg.workers == 6
    assert cfg.eof_tolerance_s == 2.0


def test_split_assignment_and_leakage(tmp_path: Path) -> None:
    path = tmp_path / "split.json"
    values = {"train": ["syndd_1"], "val": ["syndd_2"], "test": ["dad_Tester1"]}
    path.write_text(json.dumps(values), encoding="utf-8")
    assert assign_splits(path, ["dad_Tester1", "syndd_1"]) == {
        "dad_Tester1": "test",
        "syndd_1": "train",
    }
    with pytest.raises(ValueError, match="missing from frozen split"):
        assign_splits(path, ["syndd_9"])
    values["test"].append("syndd_2")
    path.write_text(json.dumps(values), encoding="utf-8")
    with pytest.raises(ValueError, match="Driver leakage: syndd_2"):
        assign_splits(path, ["syndd_1"])


def test_sampling_math() -> None:
    assert list(sample_times(1.0, 3.0, 5, 0.5)) == pytest.approx([1.6, 1.8, 2, 2.2, 2.4])
    assert len(list(sample_times(1.0, 3.0, 10))) == 20
    assert list(sample_times(1, 1.7, 5, 0.5)) == []
    assert list(sample_times(0.11, 0.4, 10)) == [0.2, 0.3]


def test_eval_streams_keep_unlabelled_gaps_and_untrimmed_boundaries(tmp_path: Path) -> None:
    job = job_for(tmp_path)
    seg = job.segments[0]
    assert list(frame_requests(job, "streams", 20, 10)) == [
        (index, seg if 4 <= index < 16 else None) for index in range(20)
    ]
    assert list(frame_requests(job, "frames", 20, 10)) == [(index, seg) for index in range(4, 16)]
    assert list(frame_requests(replace(job, split="train"), "frames", 20, 10)) == [(10, seg)]
    overlap = replace(seg, start_s=0.5, end_s=0.7, label="NORMAL")
    assert covering_segment((seg, overlap), 0.5) is overlap
    assert covering_segment((seg, overlap), 0.7) is seg


def test_csv_round_trip(tmp_path: Path) -> None:
    row = dict.fromkeys(FRAME_FIELDS, "")
    row.update(
        path="streams/val/a/v/0000000100.jpg",
        video="C:/raw/video,1.MP4",
        label="UNLABELLED",
        t_s="0.100000000",
    )
    path = tmp_path / "manifest.csv"
    write_csv(path, FRAME_FIELDS, [row])
    assert list(read_csv(path)) == [row]


def write_test_video(path: Path, width: int = 64, height: int = 48, count: int = 20) -> None:
    writer = cv2.VideoWriter(str(path), cv2.VideoWriter_fourcc(*"MJPG"), 10, (width, height))
    if not writer.isOpened():
        writer.release()
        pytest.skip("OpenCV MJPG writer codec is unavailable")
    try:
        for index in range(count):
            writer.write(np.full((height, width, 3), index + 80, dtype=np.uint8))
    finally:
        writer.release()
    reader = cv2.VideoCapture(str(path))
    opened = reader.isOpened()
    reader.release()
    if not opened:
        pytest.skip("OpenCV MJPG reader codec is unavailable")


def test_video_extraction_and_resume(tmp_path: Path) -> None:
    job = job_for(tmp_path)
    write_test_video(job.recording.path)

    result = extract_video(job)
    assert not result.error
    assert result.duration_s == pytest.approx(2)
    frames = list(read_csv(result.manifests["frames"]))
    streams = list(read_csv(result.manifests["streams"]))
    assert len(frames) == 12
    assert len(streams) == 20
    assert [row["label"] for row in streams] == ["UNLABELLED"] * 4 + ["EATING"] * 12 + [
        "UNLABELLED"
    ] * 4
    assert len(list(job.out_root.rglob("*.jpg"))) == 32
    image_path = job.out_root / frames[0]["path"]
    image = cv2.imread(str(image_path), cv2.IMREAD_UNCHANGED)
    assert image.shape == (224, 224)
    assert image.mean() == pytest.approx(84, abs=2)
    mtime = image_path.stat().st_mtime_ns
    resumed = extract_video(job)
    assert resumed == result
    assert image_path.stat().st_mtime_ns == mtime


def test_corrupt_video_does_not_publish_done_marker(tmp_path: Path) -> None:
    job = job_for(tmp_path)
    job.recording.path.write_bytes(b"corrupt")
    result = extract_video(job)
    assert result.error
    assert not result.manifests
    assert not list(job.out_root.rglob("_done.json"))


@pytest.mark.parametrize(("decoded", "failure"), [(27, False), (7, True)])
def test_early_eof_keeps_rows_and_clips_segments(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, decoded: int, failure: bool
) -> None:
    cfg = load_data_config(Path(__file__).resolve().parents[1] / "configs" / "data.yaml")
    job = job_for(tmp_path)
    recording = job.recording
    recording.path.touch()
    seg = replace(job.segments[0], end_s=2.9)
    outside = replace(seg, start_s=2.9, end_s=3.0, segment_id="outside")
    inventory = Inventory(recordings=[recording], segments=[seg, outside])
    monkeypatch.setattr(prepare_data, "syndd_segments", lambda *_: inventory)
    monkeypatch.setattr(prepare_data, "dad_clips", lambda *_: Inventory())
    split = tmp_path / "split.json"
    split.write_text(
        json.dumps({"train": [], "val": [recording.driver_id], "test": []}), encoding="utf-8"
    )
    cfg = replace(cfg, split_file=split, out_root=job.out_root, workers=1)
    opened = []

    class Capture:
        def __init__(self, path: str) -> None:
            assert path == str(recording.path)
            opened.append(path)
            self.position = 0

        def isOpened(self) -> bool:
            return True

        def get(self, prop: int) -> float:
            return {cv2.CAP_PROP_FPS: 10.0, cv2.CAP_PROP_FRAME_COUNT: 30.0}[prop]

        def grab(self) -> bool:
            self.position += 1
            return self.position <= decoded

        def retrieve(self) -> tuple[bool, np.ndarray]:
            assert self.position <= decoded
            return True, np.full((48, 64), 80, dtype=np.uint8)

        def release(self) -> None:
            pass

    monkeypatch.setattr(cv2, "VideoCapture", Capture)
    logger = logging.getLogger(__name__)
    path = prepare(cfg, logger)
    stats = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
    assert stats["truncated_tail"] == [
        {
            "video": str(recording.path),
            "dropped_timestamps": 30 - decoded,
            "seconds": pytest.approx((30 - decoded) / 10),
        }
    ]
    assert (str(recording.path) in stats["corrupt_videos"]) is failure
    assert len(stats["annotation_warnings"]) == 2
    assert stats["eval_stream_hours"]["val"] == pytest.approx(decoded / 10 / 3600)
    segments = list(read_csv(cfg.out_root / "segments.csv"))
    assert [row["segment_id"] for row in segments] == [seg.segment_id]
    assert float(segments[0]["end_s"]) == pytest.approx(decoded / 10)
    assert len(list(read_csv(cfg.out_root / "frames_val.csv"))) == decoded - 4
    stream = list(read_csv(cfg.out_root / "streams_val.csv"))
    assert [float(row["t_s"]) for row in stream] == pytest.approx(
        [index / 10 for index in range(decoded)]
    )
    assert all((cfg.out_root / row["path"]).is_file() for row in stream)
    assert len(list(cfg.out_root.rglob("_done.json"))) == (0 if failure else 2)

    if not failure:
        prepare(cfg, logger)
        resumed = json.loads(path.with_suffix(".json").read_text(encoding="utf-8"))
        assert resumed == stats
        assert len(opened) == 1


def test_prepare_dry_run_and_dad_eval_manifest(tmp_path: Path) -> None:
    config = load_data_config(Path(__file__).resolve().parents[1] / "configs" / "data.yaml")
    syndd = tmp_path / "syndd" / "user_id_1"
    syndd.mkdir(parents=True)
    (syndd / "Rear_view_user_id_1_NoAudio_5.MP4").touch()
    (syndd / "user_id_1.csv").write_text(
        "Filename,Camera View,Activity Type,Start Time,End Time,Label (Primary),Appearance Block\n"
        "Rearview_user_id_1_5,Rearview,Distracted Behavior,00:00:00,00:00:02,Class 4,None\n",
        encoding="utf-8",
    )
    dad = tmp_path / "dad" / "Tester1" / "drinking" / "front_IR"
    dad.mkdir(parents=True)
    for index in (0, 1, 3):
        assert cv2.imwrite(str(dad / f"img_{index}.png"), np.full((16, 32), 80, dtype=np.uint8))
    split = tmp_path / "split.json"
    split.write_text(
        json.dumps({"train": ["syndd_1"], "val": [], "test": ["dad_Tester1"]}), encoding="utf-8"
    )
    cfg = replace(
        config,
        syndd_root=syndd.parent,
        dad_root=dad.parents[2],
        dad_fps=10,
        split_file=split,
        out_root=tmp_path / "output",
        workers=1,
    )
    logger = logging.getLogger(__name__)
    stats_path = prepare(cfg, logger, dry_run=True)
    assert stats_path.is_file()
    assert not list(cfg.out_root.rglob("*.csv"))
    assert not list(cfg.out_root.rglob("*.jpg"))
    stats = json.loads(stats_path.with_suffix(".json").read_text(encoding="utf-8"))
    assert stats["by_split"]["train"]["EATING"]["segments"] == 1
    assert stats["missing_image_indices"] == {str(dad): 1}

    prepare(cfg, logger, only="eval")
    streams = list(read_csv(cfg.out_root / "streams_test.csv"))
    assert [float(row["t_s"]) for row in streams] == [0, 0.1, 0.3]
    assert all(row["label"] == "DRINKING" and row["modality"] == "ir" for row in streams)
    segments = list(read_csv(cfg.out_root / "segments.csv"))
    assert {row["segment_id"] for row in segments} >= {streams[0]["segment_id"]}
    image = cv2.imread(str(cfg.out_root / streams[0]["path"]), cv2.IMREAD_GRAYSCALE)
    assert image.shape == (224, 224)
    assert not image[0].any()
    assert image[112].mean() == pytest.approx(80, abs=1)
