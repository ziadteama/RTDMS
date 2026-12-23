"""Synthetic Night IR2 subset download: catalog, CRC resume, no network."""

import json
import sys
import zipfile
import zlib
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_extra as extra  # noqa: E402
import texting_night as night  # noqa: E402


def member(driver, action, frame, sub=None, act=None):
    sub = driver if sub is None else sub
    act = action if act is None else act
    return f"Night-IR2/IR2/S{driver}/AC{action}/IR2_SUB{sub}ACT{act}F{frame}.tiff"


def payload(driver, action, frame):
    return f"{driver}:{action}:{frame}".encode()


def write_archive(path, clips, extras=()):
    with zipfile.ZipFile(path, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        for driver, action, frames in clips:
            for frame in frames:
                archive.writestr(member(driver, action, frame), payload(driver, action, frame))
        for name, data in extras:
            archive.writestr(name, data)
    return path.read_bytes()


def full_clips(frames=(1,)):
    return [
        (driver, action, frames)
        for driver in range(1, night.DRIVERS + 1)
        for action in range(1, night.ACTIONS + 1)
    ]


def install(tmp_path, monkeypatch, blob):
    extra_dir = tmp_path / "extra"
    extra_dir.mkdir()
    (extra_dir / "3mdad-central.zip").write_bytes(blob)
    (extra_dir / "3mdad-ir2").mkdir()
    sources = extra_dir / "3mdad-ir2" / "sources.json"
    sources.write_text('["keep"]')
    monkeypatch.setattr(night, "BASE", tmp_path)
    monkeypatch.setattr(extra, "CENTRAL", 0)

    def fetch(a, b):
        return blob[a:b]

    monkeypatch.setattr(extra, "fetch", fetch)
    return extra_dir, sources


def test_selects_every_sixth_frame_and_writes_manifest(tmp_path, monkeypatch):
    archive = tmp_path / "src.zip"
    blob = write_archive(archive, full_clips(range(1, 14)))
    extra_dir, sources = install(tmp_path, monkeypatch, blob)
    night.run()
    rows = json.loads((extra_dir / "night-six.json").read_text())
    assert sources.read_text() == '["keep"]'
    assert {row["frame"] for row in rows} == {1, 7, 13}
    assert len(rows) == night.DRIVERS * night.ACTIONS * 3
    first = rows[0]
    assert first == {
        "driver": 1,
        "action": 1,
        "frame": 1,
        "name": "IR2_SUB1ACT1F1.tiff",
        "crc": zlib.crc32(payload(1, 1, 1)),
    }
    saved = extra_dir / "3mdad-ir2" / first["name"]
    assert saved.read_bytes() == payload(1, 1, 1)
    assert not list((extra_dir / "3mdad-ir2").glob("*.part"))


def test_limit_skips_manifest_until_complete(tmp_path, monkeypatch):
    blob = write_archive(tmp_path / "src.zip", full_clips())
    extra_dir, sources = install(tmp_path, monkeypatch, blob)
    night.run(limit=3)
    assert not (extra_dir / "night-six.json").exists()
    assert sources.read_text() == '["keep"]'
    night.run()
    rows = json.loads((extra_dir / "night-six.json").read_text())
    assert len(rows) == night.DRIVERS * night.ACTIONS


def test_resume_keeps_crc_ok_file_and_rejects_bad_crc(tmp_path, monkeypatch):
    blob = write_archive(tmp_path / "src.zip", full_clips())
    extra_dir, _ = install(tmp_path, monkeypatch, blob)
    kept = extra_dir / "3mdad-ir2" / "IR2_SUB1ACT1F1.tiff"
    kept.write_bytes(payload(1, 1, 1))
    night.run(limit=1)
    assert kept.read_bytes() == payload(1, 1, 1)
    kept.write_bytes(b"corrupt")
    with pytest.raises(ValueError, match="CRC mismatch"):
        night.run(limit=1)
    assert kept.read_bytes() == b"corrupt"


def test_rejects_gap_mismatch_and_short_subject_list(tmp_path, monkeypatch):
    clips = full_clips()
    clips[0] = (1, 1, (1, 3))
    blob = write_archive(tmp_path / "gap.zip", clips)
    install(tmp_path, monkeypatch, blob)
    with pytest.raises(ValueError, match="contiguous"):
        night.run()

    mismatch = tmp_path / "mismatch"
    mismatch.mkdir()
    blob = write_archive(
        mismatch / "src.zip",
        full_clips(),
        extras=[(member(1, 1, 1, sub=2), b"x")],
    )
    install(mismatch, monkeypatch, blob)
    with pytest.raises(ValueError, match="S/AC mismatch"):
        night.run()

    short = tmp_path / "short"
    short.mkdir()
    blob = write_archive(short / "src.zip", full_clips()[:-16])
    install(short, monkeypatch, blob)
    with pytest.raises(ValueError, match="subjects"):
        night.run()


def test_progress_every_200(tmp_path, monkeypatch, capsys):
    blob = write_archive(tmp_path / "src.zip", full_clips())
    install(tmp_path, monkeypatch, blob)
    night.run()
    printed = capsys.readouterr().out.splitlines()
    assert "200" in printed
    assert "400" not in printed


def test_cli_limit(monkeypatch):
    seen = {}

    def fake_run(limit=None):
        seen["limit"] = limit

    monkeypatch.setattr(night, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["texting_night.py", "--limit", "4"])
    night.main()
    assert seen["limit"] == 4
