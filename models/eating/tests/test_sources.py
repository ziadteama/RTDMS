"""Small fixtures following the on-disk SynDD A1 and DAD layouts."""

import csv
from pathlib import Path

import pytest

from rtdms_eating.datasets.sources import dad_clips, syndd_segments

HEADER = [
    "Filename",
    "Camera View",
    "Activity Type",
    "Start Time",
    "End Time",
    "Label (Primary)",
    "Appearance Block",
]
LABELS = {0: "NORMAL", 1: "DRINKING", 4: "EATING"}
SKIP = {9, 10}


def syndd_fixture(root: Path) -> Path:
    driver = root / "user_id_13522"
    driver.mkdir()
    for block in (5, 7, 8):
        (driver / f"Rear_view_user_id_13522_NoAudio_{block}.MP4").touch()
    return driver / f"{driver.name}.csv"


def write_rows(path: Path, rows: list[tuple]) -> None:
    with path.open("w", encoding="utf-8-sig", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(HEADER)
        for name, view, start, end, code in rows:
            writer.writerow(
                (name, view, "Distracted Behavior", start, end, f"Class {code}", "None")
            )


def test_camera_selection_and_forward_fill(tmp_path: Path) -> None:
    path = syndd_fixture(tmp_path)
    write_rows(
        path,
        [
            ("Dashboard_User_id_13522_5", "Dashboard", "00:00:00", "00:00:02", 4),
            ("Rearview_User_id_13522_5", "Rearview", "00:00:01", "00:00:02", 0),
            ("", "", "00:00:02", "00:00:04", 1),
            ("", "", "00:00:04", "00:00:05", 9),
            ("Dashboard_User_id_13522_7", "Dashboard", "00:00:07", "00:00:08", 4),
            ("Dashboard_User_id_13522_6", "Dashboard", "00:00:07", "00:00:08", 4),
            ("Rear_view_User_id_13522_8", "Rear View", "00:00:07", "00:00:07", 1),
        ],
    )
    inventory = syndd_segments(tmp_path, LABELS, SKIP)
    assert [(s.label, s.start_s, s.video_path.stem[-1]) for s in inventory.segments] == [
        ("NORMAL", 1, "5"),
        ("DRINKING", 2, "5"),
        ("EATING", 7, "7"),
    ]
    assert {s.driver_id for s in inventory.segments} == {"syndd_13522"}
    assert len(inventory.recordings) == 3
    assert inventory.skipped == {
        "other_camera_view": 1,
        "configured_class_skip": 1,
        "invalid_interval": 1,
    }
    assert len(inventory.unmatched) == 2
    assert any("block 6" in item for item in inventory.missing)


def test_unknown_syndd_labels_include_all_offending_rows(tmp_path: Path) -> None:
    path = syndd_fixture(tmp_path)
    write_rows(
        path,
        [
            ("Rearview_User_id_13522_5", "Rear View", "00:00:00", "00:00:01", 99),
            ("", "", "00:00:01", "00:00:02", 98),
        ],
    )
    with pytest.raises(ValueError, match="Unknown SynDD labels") as error:
        syndd_segments(tmp_path, LABELS, SKIP)
    assert ".csv:2" in str(error.value) and "Class 99" in str(error.value)
    assert ".csv:3" in str(error.value) and "Class 98" in str(error.value)


def test_dad_front_ir_order_and_labels(tmp_path: Path) -> None:
    tester = tmp_path / "Tester1"
    labels = {"drinking": "DRINKING", "normal_driving_1": "NORMAL"}
    for name in labels:
        for view in ("front_IR", "top_IR"):
            folder = tester / name / view
            folder.mkdir(parents=True)
            for i in range(11, -1, -1):
                (folder / f"img_{i}.png").touch()
    inventory = dad_clips(tmp_path, labels, 45)
    assert [s.label for s in inventory.segments] == ["DRINKING", "NORMAL"]
    assert all(s.end_s == pytest.approx(12 / 45) for s in inventory.segments)
    assert all(rec.path.name == "front_IR" for rec in inventory.recordings)
    assert inventory.recordings[0].images[2][1].name == "img_2.png"
    (tester / "drinking" / "front_IR" / "img_2.png").unlink()
    sparse = dad_clips(tmp_path, labels, 45)
    assert sparse.segments[0].end_s == pytest.approx(12 / 45)
    assert list(sparse.missing_frames.values()) == [1]
    assert sparse.recordings[0].images[2][0] == 3
    (tester / "unexpected").mkdir()
    with pytest.raises(ValueError, match=r"(?s)Unknown DAD folders:.*unexpected"):
        dad_clips(tmp_path, labels, 45)
