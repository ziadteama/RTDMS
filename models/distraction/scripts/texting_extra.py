"""Read a reproducible sample of original 3MDAD Night IR2 from the authors' Kaggle archive."""

import argparse
import json
import re
import struct
import time
import zipfile
import zlib
from collections import defaultdict
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import requests

URL = "https://api.kaggle.com/v1/datasets/download/anouarbenkhalifa/3mdad-multimodal-driver-action-distraction"
SIZE = 38340160024
CENTRAL = SIZE - 67574938


def fetch(a, b):
    for i in range(5):
        try:
            result = requests.get(
                URL, headers={"Range": f"bytes={a}-{b - 1}"}, timeout=40, stream=True
            )
            with result:
                if (
                    result.status_code != 206
                    or result.headers.get("Content-Range") != f"bytes {a}-{b - 1}/{SIZE}"
                ):
                    raise ValueError(f"archive changed or unavailable {result.status_code}")
                if len(result.content) != b - a:
                    raise ValueError("short read")
                return result.content
        except (ValueError, requests.RequestException):
            if i == 4:
                raise
            time.sleep(2**i)


def unpack(raw, info):
    if raw[:4] != b"PK\x03\x04":
        raise ValueError("missing ZIP header")
    n, m = struct.unpack_from("<HH", raw, 26)
    if raw[30 : 30 + n].decode() != info.filename:
        raise ValueError("unexpected member")
    start = 30 + n + m
    content = zlib.decompress(raw[start : start + info.compress_size], -15)
    if len(content) != info.file_size or zlib.crc32(content) != info.CRC:
        raise ValueError("CRC mismatch")
    return content


def run(folder):
    folder.mkdir(exist_ok=True, parents=True)
    central = folder / "3mdad-central.zip"
    if not central.exists():
        central.write_bytes(fetch(CENTRAL, SIZE))
    groups = defaultdict(list)
    with zipfile.ZipFile(central) as archive:
        for info in archive.infolist():
            m = re.fullmatch(
                r"Night-IR2/IR2/S(\d+)/AC(\d+)/IR2_SUB\d+ACT\d+F(\d+)\.tiff", info.filename, re.I
            )
            if m:
                driver, action, frame = map(int, m.groups())
                groups[driver, action].append((frame, info))
    selected = []
    for _key, group in sorted(groups.items()):
        group.sort(key=lambda item: item[0])
        for fraction in [0.25, 0.75]:
            _, entry = group[int(len(group) * fraction)]
            selected.append(entry)
    print(len(groups), "action clips", len(selected), "original images", flush=True)
    out = folder / "3mdad-ir2"
    out.mkdir(exist_ok=True)

    def save(info):
        path = out / Path(info.filename).name
        if path.exists() and zlib.crc32(path.read_bytes()) == info.CRC:
            return
        offset = info.header_offset + CENTRAL
        data = unpack(fetch(offset, offset + info.compress_size + 256), info)
        tmp = path.with_suffix(".part")
        tmp.write_bytes(data)
        tmp.replace(path)

    with ThreadPoolExecutor(4) as pool:
        for i, _ in enumerate(pool.map(save, selected), 1):
            if i % 100 == 0:
                print(i, flush=True)
    (out / "sources.json").write_text(json.dumps([s.filename for s in selected]))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    run(p.parse_args().folder)
