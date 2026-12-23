"""Synthetic sequential coverage over a fake night-six manifest."""

import ast
import json
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_night_coverage as cover  # noqa: E402
import texting_relative  # noqa: E402
import texting_wide_masks  # noqa: E402


def imports():
    tree = ast.parse(Path(cover.__file__).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def paint(value, flip=False):
    image = np.zeros((48, 64), np.uint16)
    image[:, :32] = np.uint16(value << 8)
    image[:, 32:] = np.uint16((value // 5) << 8)
    if flip:
        image = image[:, ::-1]
    return image


def store(folder, driver, action, frame, value):
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    path = folder / name
    if not cv2.imwrite(str(path), paint(value)):
        raise RuntimeError("imwrite")
    crc = zlib.crc32(path.read_bytes())
    return {"driver": driver, "action": action, "frame": frame, "name": name, "crc": crc}


def manifest(folder, lengths):
    rows = []
    for driver in range(1, 20):
        for action in range(1, 17):
            count, value = lengths.get((driver, action), (1, 0))
            for j in range(count):
                tone = value if count == 1 else value[j]
                rows.append(store(folder, driver, action, 1 + 6 * j, tone))
    return rows


def install(tmp_path, monkeypatch, rows, tracker):
    extra = tmp_path / "extra"
    (extra / "3mdad-ir2").mkdir(parents=True, exist_ok=True)
    (extra / "night-six.json").write_text(json.dumps(rows))
    monkeypatch.setattr(cover, "BASE", tmp_path)
    monkeypatch.setattr(cover, "OUT", tmp_path / "out")
    monkeypatch.setattr(texting_relative, "mesh", tracker)

    def valid(image):
        return float(np.asarray(image).mean()) >= 100

    monkeypatch.setattr(texting_wide_masks, "valid", valid)


class Mesh:
    def __init__(self, calls, closed):
        self.calls = calls
        self.closed = closed

    def process(self, image, stamp):
        self.calls.append((np.asarray(image).copy(), stamp))
        return image

    def close(self):
        self.closed.append(len(self.calls))


def test_module_does_not_import_night_or_requests():
    found = imports()
    assert "texting_night" not in found
    assert "requests" not in found


def test_replay_keeps_misses_and_reports_phone_streaks(tmp_path, monkeypatch, capsys):
    frames = tmp_path / "extra" / "3mdad-ir2"
    frames.mkdir(parents=True)
    spec = {
        (1, 5): (3, (200, 200, 200)),
        (2, 5): (3, (200, 200, 0)),
        (3, 6): (3, (200, 200, 200)),
    }
    rows = manifest(frames, spec)
    calls, closed = [], []

    def mesh():
        return Mesh(calls, closed)

    install(tmp_path, monkeypatch, rows, mesh)
    cover.run()
    saved = json.loads((tmp_path / "out" / "night-dev" / "replay.json").read_text())
    assert [set(row) for row in saved] == [{"driver", "action", "raw", "sqrt"}] * (19 * 16)
    assert [(row["driver"], row["action"]) for row in saved] == [
        (d, a) for d in range(1, 20) for a in range(1, 17)
    ]
    by_key = {(row["driver"], row["action"]): row for row in saved}
    assert by_key[1, 5]["raw"] == [True, True, True]
    assert by_key[2, 5]["raw"] == [True, True, False]
    assert by_key[2, 5]["sqrt"] == [True, True, False]
    assert by_key[3, 6]["raw"] == [True, True, True]
    assert by_key[1, 1]["raw"] == [False]
    assert len(closed) == 19 * 16 * 2
    assert closed[0] == 1 and closed[1] == 2
    assert [stamp for _image, stamp in calls[8:11]] == [0.0, 0.2, 0.4]
    raw_image, sqrt_image = calls[8][0], calls[11][0]
    assert raw_image.shape == (192, 256)
    assert raw_image[:, 0].mean() > raw_image[:, -1].mean()
    lut = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)
    assert np.array_equal(sqrt_image, lut[raw_image])
    assert not list((tmp_path / "out").rglob("*.tiff"))
    assert not list((tmp_path / "out").rglob("*.part"))
    printed = capsys.readouterr().out.splitlines()
    assert printed == ["raw 5 1 18", "raw 6 1 18", "sqrt 5 1 18", "sqrt 6 1 18"]


def test_rejects_unsorted_gap_and_bad_crc(tmp_path, monkeypatch):
    folder = tmp_path / "extra" / "3mdad-ir2"
    folder.mkdir(parents=True)
    rows = manifest(folder, {})
    rows[0], rows[1] = rows[1], rows[0]
    install(tmp_path, monkeypatch, rows, lambda: pytest.fail("mesh"))
    with pytest.raises(ValueError, match="unsorted"):
        cover.run()

    gap = manifest(folder, {(1, 1): (2, (0, 0))})
    gap[1]["frame"] = 13
    gap[1]["name"] = "IR2_SUB1ACT1F13.tiff"
    install(tmp_path, monkeypatch, gap, lambda: pytest.fail("mesh"))
    with pytest.raises(ValueError, match="frames"):
        cover.run()

    bad = manifest(folder, {})
    bad[0]["crc"] = (bad[0]["crc"] + 1) & 0xFFFFFFFF
    install(tmp_path, monkeypatch, bad, lambda: pytest.fail("mesh"))
    with pytest.raises(ValueError, match="crc"):
        cover.run()
    assert not (tmp_path / "out" / "night-dev" / "replay.json").exists()


def test_close_runs_when_process_fails(tmp_path, monkeypatch):
    folder = tmp_path / "extra" / "3mdad-ir2"
    folder.mkdir(parents=True)
    rows = manifest(folder, {})
    closed = []

    class Boom:
        def process(self, _image, _stamp):
            raise RuntimeError("boom")

        def close(self):
            closed.append(True)

    install(tmp_path, monkeypatch, rows, Boom)
    with pytest.raises(RuntimeError, match="boom"):
        cover.run()
    assert closed == [True]
    assert not (tmp_path / "out" / "night-dev" / "replay.json").exists()
