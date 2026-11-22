import logging
from dataclasses import replace
from pathlib import Path

from rtdms_eating.datasets import sources
from rtdms_eating.datasets.mirror_split import (
    analyze_participant_ranges,
    holdout_split,
    participant_ranges,
)
from rtdms_eating.datasets.prepare_data import DnaMirrorConfig, load_data_config, prepare


def _chunks(*participants_and_lengths):
    return [
        {"participant_id": str(participant), "frame_start": "20", "frame_end": str(19 + length)}
        for participant, length in participants_and_lengths
    ]


def test_participant_ranges_use_inclusive_anchors_in_vp_order():
    chunks = {
        "eating": _chunks((2, 90), (12, 55), (10, 40), (1, 30), (10, 42), (12, 42)),
        "drinking": _chunks((2, 25), (1, 30)),
    }
    clips = [
        ("eating", index, frames)
        for index, frames in [(2, 90), (5, 39), (7, 42), (9, 40), (10, 90), (11, 55), (14, 89)]
    ]
    clips.append(("drinking", 5, 90))
    assert participant_ranges(clips[::-1], chunks) == {
        ("eating", 2): frozenset({1, 10}),
        ("eating", 5): frozenset({10}),
        ("eating", 7): frozenset({10}),
        ("eating", 9): frozenset({10}),
        ("eating", 10): frozenset({10, 12}),
        ("eating", 11): frozenset({12}),
        ("eating", 14): frozenset({12, 2}),
        ("drinking", 5): frozenset({1, 2}),
    }


def test_discards_bad_anchor_before_computing_ranges():
    clips = [("eating", index, frames) for index, frames in enumerate([40, 30, 40, 55])]
    chunks = {"eating": _chunks((1, 30), (10, 40), (12, 55))}
    possible, discarded = analyze_participant_ranges(clips, chunks)
    assert discarded == {"eating": 1}
    assert possible == {
        ("eating", 0): frozenset({10}),
        ("eating", 1): frozenset({10}),
        ("eating", 2): frozenset({10}),
        ("eating", 3): frozenset({12}),
    }


def test_anchor_subsequence_tie_prefers_earliest_index():
    clips = [("eating", 1, 40), ("eating", 2, 30)]
    chunks = {"eating": _chunks((1, 30), (10, 40), (2, 55))}
    possible, discarded = analyze_participant_ranges(clips[::-1], chunks)
    assert discarded == {"eating": 1}
    assert possible == {("eating", 1): frozenset({10}), ("eating", 2): frozenset({10, 2})}


def test_holdout_split():
    possible = {
        ("eating", 0): frozenset({1, 10}),
        ("eating", 1): frozenset({2, 12}),
        ("eating", 2): frozenset({10, 12}),
    }
    assert holdout_split(possible, {1, 10}) == {
        ("eating", 0): "val",
        ("eating", 1): "train",
        ("eating", 2): "drop",
    }


def test_mirror_config_uses_driver_split(tmp_path, monkeypatch, caplog):
    clips_root = tmp_path / "clips"
    for folder, indices in (("train", range(5)), ("test", [0])):
        activity = clips_root / folder / "eating"
        activity.mkdir(parents=True)
        for index in indices:
            (activity / f"inner_mirror{index}.mp4").touch()

    split_file = tmp_path / "mirror_driver_split.csv"
    split_file.write_text(
        "activity,file,frames,possible,split\n"
        "eating,inner_mirror0.mp4,50,1,val\n"
        "eating,inner_mirror1.mp4,50,1,val\n"
        "eating,inner_mirror2.mp4,50,1;2,drop\n"
        "eating,inner_mirror3.mp4,50,2;12,train\n"
        "eating,inner_mirror4.mp4,50,12,train\n",
        encoding="utf-8",
    )
    config = Path(__file__).resolve().parents[1] / "configs" / "data_v6_mirror.yaml"
    local_config = tmp_path / config.name
    contents = config.read_text(encoding="utf-8").replace(
        r"D:\rtdms-data\eating\mirror_driver_split.csv", split_file.name
    )
    local_config.write_text(
        contents.replace("val_fraction: 0.15", "val_fraction: 1"), encoding="utf-8"
    )
    cfg = load_data_config(local_config)
    assert isinstance(cfg, DnaMirrorConfig)
    assert cfg.split_file == split_file
    cfg = replace(cfg, clips_root=clips_root, out_root=tmp_path / "out")
    calls = []

    def frame_count(path):
        calls.append(path.name)
        return 50

    monkeypatch.setattr(sources, "_video_fps", lambda path, fallback: 25)
    monkeypatch.setattr(sources, "_video_frame_count", frame_count)
    with caplog.at_level(logging.INFO):
        inventory, assignments = sources.dna_mirror_clips(
            cfg.clips_root, cfg.mapping, split_file=cfg.split_file
        )
    assert "Ignoring val_fraction" in caplog.text
    assert inventory.skipped == {"mirror_ambiguous_driver": 1}
    assert "inner_mirror2.mp4" not in calls
    assert [rec.driver_id for rec in inventory.recordings] == [
        "dnam_vp1",
        "dnam_vp1",
        "dnam_train_eating_3",
        "dnam_vp12",
        "dnam_test_eating_0",
    ]
    assert [seg.driver_id for seg in inventory.segments] == [
        rec.driver_id for rec in inventory.recordings
    ]
    assert assignments == {
        "dnam_vp1": "val",
        "dnam_train_eating_3": "train",
        "dnam_vp12": "train",
        "dnam_test_eating_0": "test",
    }

    prepare(cfg, logging.getLogger(__name__), only="segments")
    manifest = (cfg.out_root / "segments.csv").read_text(encoding="utf-8")
    assert "inner_mirror2" not in manifest
    assert "dnam_vp1" in manifest
