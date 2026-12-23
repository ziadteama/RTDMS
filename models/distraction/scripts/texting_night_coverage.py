"""Sequential Night IR2 coverage replay. Persist validity only."""

import json
import zlib

import cv2
import numpy as np
import texting_relative
import texting_wide_masks
from texting_wide_data import BASE, OUT

DRIVERS = 19
ACTIONS = 16
STEP = 6
STREAK = 3
PHONE = (5, 6)
# Assumed 5 Hz clock: tick j is at j * 0.2 s. No timestamps in the manifest.
CLOCK = 0.2
LUT = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)


def need_int(value, label):
    if type(value) is not int:
        raise ValueError(label)
    return value


def parse_row(row):
    keys = {"driver", "action", "frame", "name", "crc"}
    if not isinstance(row, dict) or set(row) != keys or not isinstance(row["name"], str):
        raise ValueError("manifest")
    driver = need_int(row["driver"], "driver")
    action = need_int(row["action"], "action")
    frame = need_int(row["frame"], "frame")
    crc = need_int(row["crc"], "crc")
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    if row["name"] != name or not 0 <= crc <= 0xFFFFFFFF:
        raise ValueError("name")
    return driver, action, frame, name, crc


def manifest():
    rows = json.loads((BASE / "extra" / "night-six.json").read_text())
    if not isinstance(rows, list) or not rows:
        raise ValueError("manifest")
    parsed = [parse_row(row) for row in rows]
    if parsed != sorted(parsed):
        raise ValueError("unsorted")
    groups = {}
    for item in parsed:
        groups.setdefault((item[0], item[1]), []).append(item)
    expected = {(d, a) for d in range(1, DRIVERS + 1) for a in range(1, ACTIONS + 1)}
    if set(groups) != expected:
        raise ValueError("groups")
    for items in groups.values():
        frames = [item[2] for item in items]
        if frames != [1 + STEP * j for j in range(len(frames))]:
            raise ValueError("frames")
    return groups


def decode(name, crc):
    path = BASE / "extra" / "3mdad-ir2" / name
    raw = path.read_bytes()
    if zlib.crc32(raw) != crc:
        raise ValueError("crc")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 2 or image.dtype != np.uint16:
        raise ValueError("image")
    grey = cv2.medianBlur((image >> 8).astype(np.uint8), 3)
    return cv2.resize(grey, (256, 192), interpolation=cv2.INTER_AREA)


def track(frames):
    tracker = texting_relative.mesh()
    try:
        return [
            bool(texting_wide_masks.valid(tracker.process(frame, j * CLOCK)))
            for j, frame in enumerate(frames)
        ]
    finally:
        tracker.close()


def cover(driver, action, items):
    frames = [decode(name, crc) for _d, _a, _f, name, crc in items]
    record = {
        "driver": driver,
        "action": action,
        "raw": track(frames),
        "sqrt": track([LUT[frame] for frame in frames]),
    }
    del frames
    return record


def streak(flags):
    return any(all(flags[i : i + STREAK]) for i in range(len(flags) - STREAK + 1))


def report(rows):
    for mode in ("raw", "sqrt"):
        for action in PHONE:
            chosen = [row[mode] for row in rows if row["action"] == action]
            hits = sum(streak(flags) for flags in chosen)
            print(f"{mode} {action} {hits} {len(chosen) - hits}", flush=True)


def write(rows):
    dest = OUT / "night-dev"
    dest.mkdir(parents=True, exist_ok=True)
    path = dest / "replay.json"
    tmp = path.with_suffix(".part")
    tmp.write_text(json.dumps(rows))
    tmp.replace(path)


def run():
    cv2.setNumThreads(1)
    groups = manifest()
    rows = [cover(driver, action, items) for (driver, action), items in groups.items()]
    write(rows)
    report(rows)


def main():
    run()


if __name__ == "__main__":
    main()
