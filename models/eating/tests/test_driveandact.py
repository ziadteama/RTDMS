import csv
import json
import logging
from collections import Counter
from dataclasses import replace
from pathlib import Path

import pytest

from rtdms_eating.config import ConfigError
from rtdms_eating.datasets import sources
from rtdms_eating.datasets.prepare_data import (
    DriveActConfig,
    VideoJob,
    frame_requests,
    load_data_config,
    prepare,
    read_csv,
)

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "data_v4_dna.yaml"
FILE_ID = "vp1/run1b_2018-05-29-14-02-47.kinect_color"
STEM = "vp1_run1b_2018-05-29-14-02-47"


def _write(path: Path, rows: list[tuple]) -> None:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "participant_id",
                "file_id",
                "annotation_id",
                "frame_start",
                "frame_end",
                "activity",
                "chunk_id",
            ]
        )
        writer.writerows(rows)


def _splits(path: Path, *, test_participant: int = 5) -> None:
    for split, participants in {"train": [1, 1], "val": [14], "test": [test_participant]}.items():
        _write(
            path / f"midlevel.chunks_90.split_0.{split}.csv",
            [(participant, FILE_ID, 0, 0, 0, "eating", 0) for participant in participants],
        )


def _video(videos: Path) -> Path:
    video = videos / f"{FILE_ID}.mp4"
    video.parent.mkdir(parents=True)
    video.touch()
    return video


def test_driveandact_chunks(tmp_path: Path, monkeypatch) -> None:
    annotations = tmp_path / "annotations.csv"
    _write(
        annotations,
        [
            (1, FILE_ID, 7, 90, 98, "eating", 1),
            (1, FILE_ID, 7, 0, 89, "eating", 0),
            (1, FILE_ID, 8, 99, 99, "preparing_food", 0),
            (2, "vp2/missing.kinect_color", 7, 0, 0, "eating", 0),
        ],
    )
    video = _video(tmp_path)
    probes = []

    def video_fps(path, fallback):
        probes.append((path, fallback))
        return 20

    monkeypatch.setattr(sources, "_video_fps", video_fps)
    cfg = load_data_config(CONFIG)
    assert isinstance(cfg, DriveActConfig)
    inv = sources.driveandact_segments(annotations, tmp_path, cfg.mapping)
    assert probes == [(video, 15)]
    assert any("vp2/missing.kinect_color" in entry for entry in inv.missing)
    (recording,) = inv.recordings
    assert recording == sources.Recording("driveandact", "dna_vp1", video, "rgb", fps=20)
    assert recording.stem == STEM
    eating, skip = inv.segments
    assert eating == sources.Segment(
        "driveandact",
        "dna_vp1",
        video,
        0,
        99 / 20,
        "eating",
        "EATING",
        f"driveandact:{FILE_ID}:7",
        "rgb",
        kind="run",
    )
    assert (skip.label, skip.start_s, skip.end_s) == ("SKIP", 99 / 20, 100 / 20)
    job = VideoJob(
        recording,
        tuple(inv.segments),
        "val",
        ("frames", "streams"),
        tmp_path,
        cfg.roi,
        20,
        20,
        0,
        95,
    )
    assert 99 not in dict(frame_requests(job, "frames", 100, 20))
    assert dict(frame_requests(job, "streams", 100, 20))[99] == skip


@pytest.mark.parametrize(
    ("participant", "activity", "error"),
    [
        (1, "unknown", "Unknown Drive&Act activity 'unknown'"),
        (1, "drinking", "conflicting activity"),
        (2, "eating", "conflicting participant"),
    ],
)
def test_driveandact_invalid_annotations(tmp_path: Path, participant, activity, error) -> None:
    path = tmp_path / "annotations.csv"
    _write(path, [(1, FILE_ID, 0, 0, 2, "eating", 0), (participant, FILE_ID, 0, 3, 4, activity, 1)])
    with pytest.raises(ValueError, match=f"annotations.csv:3: {error}"):
        sources.driveandact_segments(path, tmp_path, {"eating": "EATING", "drinking": "DRINKING"})


def test_driveandact_split(tmp_path: Path) -> None:
    _splits(tmp_path)
    assert sources.driveandact_split(tmp_path) == {
        "dna_vp1": "train",
        "dna_vp14": "val",
        "dna_vp5": "test",
    }
    _splits(tmp_path, test_participant=1)
    with pytest.raises(ValueError, match="dna_vp1 appears in both train and test"):
        sources.driveandact_split(tmp_path)


def test_driveandact_config() -> None:
    cfg = load_data_config(CONFIG)
    assert isinstance(cfg, DriveActConfig)
    assert cfg.face_roi is not None and cfg.face_roi.tile_px == 320
    assert cfg.nir_weights == (0.05, 0.25, 0.70)
    assert cfg.drop_fallback_videos
    assert Counter(cfg.mapping.values()) == {"NORMAL": 30, "SKIP": 7, "EATING": 1, "DRINKING": 1}
    assert cfg.mapping["looking_or_moving_around (e.g. searching)"] == "NORMAL"


def test_driveandact_config_rejects_duplicate_activity(tmp_path: Path) -> None:
    path = tmp_path / "data.yaml"
    original = CONFIG.read_text(encoding="utf-8")
    path.write_text(
        original.replace("DRINKING: [drinking]", "DRINKING: [eating]"), encoding="utf-8"
    )
    with pytest.raises(ConfigError, match="Drive&Act activity appears more than once"):
        load_data_config(path)


def test_driveandact_prepare_segments(tmp_path: Path, monkeypatch) -> None:
    cfg = load_data_config(CONFIG)
    assert isinstance(cfg, DriveActConfig)
    cfg = replace(
        cfg,
        annotations_csv=tmp_path / "annotations.csv",
        videos_dir=tmp_path / "videos",
        split_dir=tmp_path,
        out_root=tmp_path / "out",
    )
    _video(cfg.videos_dir)
    _splits(cfg.split_dir)
    _write(
        cfg.annotations_csv,
        [(1, FILE_ID, 0, 0, 14, "eating", 0), (1, FILE_ID, 1, 15, 29, "preparing_food", 0)],
    )
    monkeypatch.setattr(sources, "_video_fps", lambda path, fallback: fallback)
    prepare(cfg, logging.getLogger(__name__), only="segments")
    report = json.loads((cfg.out_root / "driveandact_split.json").read_text(encoding="utf-8"))
    assert report["participant_groups"] == sources.driveandact_split(cfg.split_dir)
    assert report["videos"] == {STEM: {"split": "train", "fps": 15}}
    rows = list(read_csv(cfg.out_root / "segments.csv"))
    assert {(row["source"], row["driver"], row["split"]) for row in rows} == {
        ("driveandact", "dna_vp1", "train"),
    }
    assert [(row["kind"], row["label"]) for row in rows] == [
        ("run", "EATING"),
        ("run", "SKIP"),
        ("event", "EATING"),
    ]
    assert not (cfg.out_root / "frames").exists()
