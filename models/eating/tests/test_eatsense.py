import csv
import json
import logging
from dataclasses import replace
from pathlib import Path

import cv2
import numpy as np
import pytest

from rtdms_eating.datasets import prepare_data, sources
from rtdms_eating.datasets.face_roi import FaceRoiResult, search_tiles
from rtdms_eating.datasets.prepare_data import (
    VideoJob,
    frame_requests,
    load_data_config,
    prepare,
    read_csv,
)
from rtdms_eating.datasets.preprocessing import rgb_to_nir_gray

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "data_v3.yaml"


def _example(
    labels: Path,
    videos: Path,
    video_id: str,
    actions: list[tuple[int, str]],
    *,
    bracketed=False,
) -> Path:
    labels.mkdir(parents=True, exist_ok=True)
    videos.mkdir(parents=True, exist_ok=True)
    with (labels / f"{video_id}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["", "Project", "Action", "Imgs", "head_x"])
        for index, action in actions:
            writer.writerow([index, video_id, action, index, 0])
    name = f"out_rgb_[{video_id}]" if bracketed else video_id
    video = videos / f"{name}_anonymized.mp4"
    video.touch()
    return video


def test_eatsense_parse_runs_events_and_skip(tmp_path: Path, monkeypatch) -> None:
    class Capture:
        def __init__(self, path):
            self.fps = 20 if "out_rgb_" in path else 0

        def get(self, prop):
            assert prop == cv2.CAP_PROP_FPS
            return self.fps

        def release(self):
            pass

    monkeypatch.setattr(cv2, "VideoCapture", Capture)
    cfg = load_data_config(CONFIG)
    labels, videos = tmp_path / "labels", tmp_path / "videos"
    video = _example(
        labels,
        videos,
        "20210518_230219",
        [
            (3, "eat it"),
            (0, "move hand towards mouth"),
            (1, "eat it"),
            (2, "chewing"),
            (7, "eat it"),
            (8, "food in hand at table"),
            (9, "pick food from utensil with tool in one hand"),
            (9, "other"),
            (10, "drink"),
            (12, "drink"),
        ],
    )
    other = _example(labels, videos, "20240118_144635", [(0, "other")], bracketed=True)
    csv_path = labels / "20210518_230219.csv"
    csv_path.write_text(
        csv_path.read_text(encoding="utf-8").replace("3,20210518_230219", "3,"),
        encoding="utf-8",
    )
    inv = sources.eatsense_segments(labels, videos, cfg.mapping)
    assert inv.skipped["duplicate_eatsense_frame"] == 1
    recording, official = inv.recordings
    assert (recording.path, recording.fps) == (video, 15)
    assert (official.path, official.fps, official.stem) == (other, 20, "20240118_144635")
    runs = tuple(seg for seg in inv.segments if seg.video_path == video)
    assert [seg.label for seg in runs] == [
        "EATING",
        "EATING",
        "SKIP",
        "EATING",
        "EATING",
        "NORMAL",
        "DRINKING",
        "DRINKING",
    ]
    assert [seg.start_s for seg in runs] == pytest.approx(
        [i / 15 for i in (0, 1, 2, 3, 7, 8, 10, 12)]
    )
    assert [seg.end_s for seg in runs] == pytest.approx(
        [i / 15 for i in (1, 2, 3, 4, 8, 10, 11, 13)]
    )
    assert inv.segments[-1].end_s == 1 / 20
    events = sources.eatsense_events(list(runs), merge_gap_s=1 / 15)
    assert [(seg.label, round(seg.start_s * 15), round(seg.end_s * 15)) for seg in events] == [
        ("EATING", 0, 4),
        ("EATING", 7, 8),
        ("DRINKING", 10, 13),
    ]
    assert [seg.label for seg in sources.eatsense_events(list(runs))] == ["EATING", "DRINKING"]
    job = VideoJob(recording, runs, "val", ("frames", "streams"), tmp_path, cfg.roi, 15, 15, 0, 95)
    frames = dict(frame_requests(job, "frames", 14, 15))
    stream = dict(frame_requests(job, "streams", 14, 15))
    assert 2 not in frames and 4 not in frames
    assert stream[2].label == "SKIP" and stream[4] is None

    _example(labels, videos, "20210518_230219", [(0, "eat it"), (0, "other")])
    with pytest.raises(ValueError, match="conflicting labels for frame 0"):
        sources.eatsense_segments(labels, videos, cfg.mapping)
    _example(labels, videos, "20210518_230219", [(0, "invented action")])
    with pytest.raises(ValueError, match="Unknown EatSense Action.*invented action"):
        sources.eatsense_segments(labels, videos, cfg.mapping)


@pytest.fixture
def eatsense_config(tmp_path: Path, monkeypatch):
    monkeypatch.setattr(sources, "_video_fps", lambda path, fallback: fallback)
    return replace(
        load_data_config(CONFIG),
        labels_dir=tmp_path / "labels",
        videos_dir=tmp_path / "videos",
        test_labels_dir=tmp_path / "test_labels",
        test_videos_dir=tmp_path / "test_videos",
        out_root=tmp_path / "out",
        workers=1,
    )


@pytest.mark.parametrize(
    ("following", "window", "expected"),
    [
        ([(17, "eat it")], 1.0, ["EATING"]),
        ([(17, "drink")], 1.0, ["DRINKING"]),
        ([(17, "drink")], 0.9, ["SKIP"]),
        ([(2, "other"), (3, "eat it")], 2.0, ["SKIP"]),
        ([(2, "chewing"), (3, "drink")], 2.0, ["SKIP"]),
        ([(2, "move hand away from mouth"), (3, "eat it")], 2.0, ["SKIP"]),
        ([(3, sources.EATSENSE_APPROACH), (4, "drink")], 2.0, ["SKIP", "DRINKING"]),
        ([], 2.0, ["SKIP"]),
    ],
)
def test_eatsense_approach_context(eatsense_config, following, window, expected) -> None:
    cfg = eatsense_config
    approach = sources.EATSENSE_APPROACH
    _example(
        cfg.labels_dir,
        cfg.videos_dir,
        "20210518_230219",
        [(0, approach), (1, approach), *following],
    )
    runs = sources.eatsense_segments(
        cfg.labels_dir, cfg.videos_dir, cfg.mapping, approach_window_s=window
    ).segments
    assert [run.label for run in runs if run.source_label == approach] == expected
    if expected[-1] in ("EATING", "DRINKING"):
        (event,) = sources.eatsense_events(runs)
        assert event.label == expected[-1]
        assert event.start_s == (3 / 15 if len(expected) == 2 else 0)


def test_eatsense_drops_fallback_videos(eatsense_config, monkeypatch) -> None:
    cfg = eatsense_config
    videos = [
        _example(cfg.labels_dir, cfg.videos_dir, f"202105{day:02d}_000000", [(0, "eat it")])
        for day in (1, 2)
    ]
    videos.append(
        _example(cfg.test_labels_dir, cfg.test_videos_dir, "20240118_000000", [(0, "drink")])
    )

    def no_frames(path, count):
        yield from ()

    def calibration_failed(frames, params):
        return FaceRoiResult(None, 8, 0, None, None, False, "too_few_detections", (96, 128))

    monkeypatch.setattr(prepare_data, "sample_video", no_frames)
    monkeypatch.setattr(prepare_data, "calibrate_face_roi", calibration_failed)
    stats_path = prepare(cfg, logging.getLogger(__name__))
    expected = {str(video): "dropped: face calibration fallback" for video in videos}
    stats = json.loads((cfg.out_root / "stats.json").read_text(encoding="utf-8"))
    assert stats["roi_calibration"]["dropped_videos"] == expected
    assert stats_path.read_text(encoding="utf-8").count("dropped: face calibration fallback") == 3
    rows = list(read_csv(cfg.out_root / "roi_calibration.csv"))
    assert {row["video"] for row in rows} == expected.keys()
    assert all(row["dropped"] == row["fallback_used"] == "True" for row in rows)
    for name in ("frames_train", "frames_val", "streams_val", "streams_test", "segments"):
        assert not list(read_csv(cfg.out_root / f"{name}.csv"))
    assert not (cfg.out_root / "frames").exists()
    assert not (cfg.out_root / "streams").exists()


def test_eatsense_prepare_date_split(eatsense_config) -> None:
    cfg = eatsense_config
    for day in range(1, 6):
        for video in range(2):
            _example(
                cfg.labels_dir, cfg.videos_dir, f"202105{day:02d}_{video:06d}", [(0, "eat it")]
            )
    _example(cfg.test_labels_dir, cfg.test_videos_dir, "20240118_000000", [(0, "chewing")])
    log = logging.getLogger(__name__)
    prepare(cfg, log, only="segments")
    split_path = cfg.out_root / "eatsense_split.json"
    original = split_path.read_text(encoding="utf-8")
    prepare(cfg, log, only="segments")
    assert split_path.read_text(encoding="utf-8") == original
    split = json.loads(original)
    assert list(split["date_groups"].values()).count("val") == 1
    assert split["videos"]["20240118_000000"] == {"split": "test", "fps": 15}
    for video, metadata in split["videos"].items():
        assert metadata["split"] == split["date_groups"][f"eatsense_{video[:8]}"]
    rows = list(read_csv(cfg.out_root / "segments.csv"))
    assert {row["kind"] for row in rows} == {"run", "event"}
    assert [(row["kind"], row["label"]) for row in rows if row["split"] == "test"] == [
        ("run", "SKIP"),
    ]
    _example(cfg.test_labels_dir, cfg.test_videos_dir, "20210501_210000", [(0, "other")])
    with pytest.raises(ValueError, match="date leakage"):
        prepare(cfg, log, only="segments")


def test_nir_gray_and_whole_frame_tile() -> None:
    bgr = np.asarray([[[255, 0, 0], [0, 255, 0], [0, 0, 255], [255, 255, 255]]], dtype=np.uint8)
    gray = rgb_to_nir_gray(bgr)
    assert gray.dtype == np.uint8 and gray.shape == (1, 4)
    np.testing.assert_allclose(gray, [[13, 64, 178, 255]], atol=1)
    assert rgb_to_nir_gray(gray) is gray
    np.testing.assert_array_equal(rgb_to_nir_gray(bgr, (1, 0, 0)), bgr[..., 0])
    with pytest.raises(ValueError, match="summing to 1"):
        rgb_to_nir_gray(bgr, (0.1, 0.2, 0.3))
    assert search_tiles((480, 640), (0, 0, 1, 1), 640) == [(0, 0, 640, 480)]


def test_eatsense_config_rejects_invalid_weights(tmp_path: Path) -> None:
    config = tmp_path / "data.yaml"
    original = CONFIG.read_text(encoding="utf-8")
    config.write_text(original.replace("[0.05, 0.25, 0.70]", "[0.05, 0.25, 0.1]"), encoding="utf-8")
    with pytest.raises(ValueError, match="summing to 1"):
        load_data_config(config)
