import logging
import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import cv2
import pytest

from rtdms_eating.datasets import prepare_data
from rtdms_eating.datasets.sources import ebdd_recordings, ebdd_split, parse_ebdd_filename
from rtdms_eating.inference.temporal_filter import FilterParams
from rtdms_eating.training.events import Segment, Stream, score_ebdd, sweep_ebdd

ROOT = Path(__file__).resolve().parents[1]


@pytest.mark.parametrize(
    "label", ["ATTENTIVE", "CELL_PHONE", "PHONE", "EATING", "TEXT", "UNATTENTIVE"]
)
def test_ebdd_filename(label: str) -> None:
    assert parse_ebdd_filename(Path("category") / f"EHSAN_{label}.mp4") == ("EHSAN", label)


def test_unknown_ebdd_suffix(tmp_path: Path) -> None:
    (tmp_path / "EHSAN_DRINKING.mp4").touch()
    with pytest.raises(ValueError, match="unknown EBDD label suffix"):
        ebdd_recordings(tmp_path)


def test_ebdd_split() -> None:
    drivers = [
        "AKKAS",
        "AKTAR",
        "ALAMIN",
        "AREFIN",
        "ASIF",
        "EHSAN",
        "JEWEL",
        "NAVID",
        "RIPON",
        "SOHEL",
        "SUMON",
        "TASHRIF",
        "ZAKARIA",
    ]
    assignments = ebdd_split(drivers, seed=42)
    assert ebdd_split(reversed(drivers), seed=42) == assignments
    assert set(assignments) == set(drivers)
    assert {driver for driver, split in assignments.items() if split == "test"} == {
        "AKKAS",
        "EHSAN",
        "RIPON",
        "TASHRIF",
    }
    assert list(assignments.values()).count("val") == 2
    assert list(assignments.values()).count("train") == 7


@pytest.mark.parametrize("use_for_train", [False, True])
def test_ebdd_extraction_plan(tmp_path: Path, monkeypatch, use_for_train: bool) -> None:
    class VideoMetadata:
        def isOpened(self) -> bool:
            return True

        def get(self, prop: int) -> float:
            return {cv2.CAP_PROP_FPS: 30, cv2.CAP_PROP_FRAME_COUNT: 90}[prop]

        def release(self) -> None:
            pass

    monkeypatch.setattr(cv2, "VideoCapture", lambda _: VideoMetadata())
    videos = tmp_path / "raw"
    videos.mkdir()
    for driver in ("AKKAS", "EHSAN", "RIPON", "TASHRIF", "A", "B", "C"):
        for label in ("EATING", "CELL_PHONE"):
            (videos / f"{driver}_{label}.mp4").touch()

    cfg = prepare_data.load_data_config(ROOT / "configs" / "data_ebdd.yaml")
    assert isinstance(cfg, prepare_data.EbddConfig)
    assert not cfg.use_for_train
    cfg = replace(
        cfg, root=videos, out_root=tmp_path / "out", use_for_train=use_for_train, workers=1
    )
    jobs = []

    def record_job(job: prepare_data.VideoJob) -> prepare_data.VideoResult:
        jobs.append(job)
        return prepare_data.VideoResult({})

    monkeypatch.setattr(prepare_data, "extract_video", record_job)
    prepare_data.prepare(cfg, logging.getLogger(__name__))
    assert sum(job.split == "val" for job in jobs) == 4
    assert sum(job.split == "test" for job in jobs) == 8
    assert sum(job.split == "train" for job in jobs) == 2 * use_for_train
    for job in jobs:
        kind, rate = ("frames", 5) if job.split == "train" else ("streams", 10)
        assert job.kinds == (kind,)
        assert job.face_roi.backend == "mediapipe"
        assert job.roi.box == (0, 0, 1, 1)
        assert job.nir_weights == prepare_data.NIR_WEIGHTS
        assert job.recording.modality == "rgb_nir_style"
        (seg,) = job.segments
        assert (seg.start_s, seg.end_s) == (0, 3)
        assert seg.label == ("EATING" if seg.source_label == "EATING" else "NORMAL")
        assert len(list(prepare_data.frame_requests(job, kind, 90, 30))) == 3 * rate


def test_whole_video_scoring() -> None:
    normal, eating = (1, 0, 0), (0, 1, 0)
    segments = [
        Segment("A", "a_eating", 0, 2, "EATING", "EATING"),
        Segment("B", "b_eating", 0, 4, "EATING", "EATING"),
        Segment("A", "a_text", 0, 5, "NORMAL", "TEXT"),
        Segment("B", "b_attentive", 0, 15, "NORMAL", "ATTENTIVE"),
    ]
    frames = [
        [(0, normal), (1, eating), (1.9, eating)],
        [(0, normal), (3.9, normal)],
        [(0, eating), (1, normal), (2, eating), (3, normal), (4.9, normal)],
        [(0, normal), (14.9, normal)],
    ]
    streams = {
        (seg.driver, seg.video): Stream("ebdd", samples)
        for seg, samples in zip(segments, frames, strict=True)
    }
    params = FilterParams(ema_tau_s=0, warmup_s=0, min_on_s=0, min_off_s=0)
    report = score_ebdd(streams, segments, params)
    assert (report["caught"], report["eating_videos"], report["recall"]) == (1, 2, 0.5)
    assert report["mean_eating_fraction"] == pytest.approx(0.25)
    assert report["non_eating_seconds"] == 20
    assert report["false_alarms"] == 2
    assert report["fa_per_hour"] == pytest.approx(360)
    assert report["per_driver"]["A"]["caught"] == 1
    assert report["per_label"]["TEXT"]["fa_per_hour"] == pytest.approx(1440)
    assert report["per_label"]["EATING"]["fa_per_hour"] is None
    disabled = score_ebdd(streams, segments, FilterParams(enabled_activities=("DRINKING",)))
    assert disabled["status"] == "disabled"
    assert disabled["caught"] is None

    rows = sweep_ebdd(
        streams,
        segments,
        {"enter_EATING": [0.6, 0.8], "min_on_s": [0, 2]},
        base=params,
        split="val",
    )
    assert len(rows) == 4
    assert [row["caught"] for row in rows] == [1, 0, 1, 0]


def test_ebdd_cli_refuses_test_sweep(tmp_path: Path) -> None:
    result = subprocess.run(
        [
            sys.executable,
            str(ROOT / "scripts" / "score_ebdd.py"),
            "--probs",
            str(tmp_path / "probs.csv"),
            "--segments",
            str(tmp_path / "segments.csv"),
            "--out",
            str(tmp_path),
            "--split",
            "test",
            "--sweep",
            "{enter_EATING: [0.6]}",
        ],
        capture_output=True,
        text=True,
        check=False,
    )
    assert result.returncode == 2
    assert "allowed only on the val split" in result.stderr
