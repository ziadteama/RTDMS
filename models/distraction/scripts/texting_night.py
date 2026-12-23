"""Download every sixth original 3MDAD Night IR2 frame for offline research."""

import argparse
import json
import re
import zipfile
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import texting_extra
from texting_wide_data import BASE

DRIVERS = 19
ACTIONS = 16
STEP = 6
WORKERS = 5
PROGRESS = 200
NAME = re.compile(
    r"Night-IR2/IR2/S(\d+)/AC(\d+)/IR2_SUB(\d+)ACT(\d+)F(\d+)\.tiff",
    re.I,
)


def extra_root():
    return BASE / "extra"


def parse(filename):
    match = NAME.fullmatch(filename)
    if match is None:
        return None
    driver, action, sub, act, frame = map(int, match.groups())
    if (driver, action) != (sub, act):
        raise ValueError(f"S/AC mismatch {filename}")
    if driver < 1 or action < 1 or frame < 1:
        raise ValueError(f"IDs must start at 1: {filename}")
    return driver, action, frame


def catalog(central):
    groups = defaultdict(dict)
    with zipfile.ZipFile(central) as archive:
        for info in archive.infolist():
            parsed = parse(info.filename)
            if parsed is None:
                continue
            driver, action, frame = parsed
            clip = groups[driver, action]
            if frame in clip:
                raise ValueError(f"duplicate frame {info.filename}")
            clip[frame] = info
    if {driver for driver, _ in groups} != set(range(1, DRIVERS + 1)):
        raise ValueError("subjects must be contiguous 1..19")
    selected = []
    for driver in range(1, DRIVERS + 1):
        if {action for d, action in groups if d == driver} != set(range(1, ACTIONS + 1)):
            raise ValueError("actions must be contiguous 1..16")
        for action in range(1, ACTIONS + 1):
            frames = groups[driver, action]
            last = max(frames)
            if set(frames) != set(range(1, last + 1)):
                raise ValueError("frames must be contiguous from 1")
            for frame in range(1, last + 1, STEP):
                selected.append((driver, action, frame, frames[frame]))
    return selected


def dest_path(out, info):
    return out / Path(info.filename).name


def crc_ok(path, info):
    return path.is_file() and zlib.crc32(path.read_bytes()) == info.CRC


def require_crc(out, selected):
    for *_, info in selected:
        path = dest_path(out, info)
        if path.exists() and not crc_ok(path, info):
            raise ValueError(f"CRC mismatch {path.name}")


def save(out, info):
    path = dest_path(out, info)
    if path.exists():
        if not crc_ok(path, info):
            raise ValueError(f"CRC mismatch {path.name}")
        return
    offset = info.header_offset + texting_extra.CENTRAL
    data = texting_extra.unpack(
        texting_extra.fetch(offset, offset + info.compress_size + 256), info
    )
    tmp = path.with_suffix(".part")
    tmp.write_bytes(data)
    tmp.replace(path)


def rows(selected):
    return [
        {
            "driver": driver,
            "action": action,
            "frame": frame,
            "name": Path(info.filename).name,
            "crc": int(info.CRC),
        }
        for driver, action, frame, info in selected
    ]


def complete(out, selected):
    return all(crc_ok(dest_path(out, info), info) for *_, info in selected)


def run(limit=None):
    if limit is not None and limit < 0:
        raise ValueError("limit must be >= 0")
    folder = extra_root()
    folder.mkdir(exist_ok=True, parents=True)
    central = folder / "3mdad-central.zip"
    if not central.exists():
        central.write_bytes(texting_extra.fetch(texting_extra.CENTRAL, texting_extra.SIZE))
    selected = catalog(central)
    out = folder / "3mdad-ir2"
    out.mkdir(exist_ok=True)
    require_crc(out, selected)
    todo = selected if limit is None else selected[:limit]
    print(len(selected), "selected", len(todo), "this run", flush=True)
    with ThreadPoolExecutor(WORKERS) as pool:
        for i, _ in enumerate(pool.map(lambda item: save(out, item[3]), todo), 1):
            if i % PROGRESS == 0:
                print(i, flush=True)
    if complete(out, selected):
        (folder / "night-six.json").write_text(json.dumps(rows(selected)))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--limit", type=int)
    run(parser.parse_args().limit)


if __name__ == "__main__":
    main()
