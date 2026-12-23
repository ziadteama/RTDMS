"""Offline 3MDAD Night IR2 texting scores. Fusion owns alerts. No frames are stored."""

import argparse
import hashlib
import json
import zlib
from math import ceil
from statistics import median

import cv2
import numpy as np
import onnxruntime as ort
from dms_fusion import decide
from texting_wide_data import BASE, OUT

from rtdms_distraction.texting import Texting

DRIVERS = 19
ACTIONS = 16
FOLDS = 5
STEP = 6
# Sample j is source frame 1+6*j of a 30 fps clip, so the estimated clock is j*0.2 s.
CLOCK = 0.2
HIGH = 0.25
LOW = 0.15
DWELL = 0.39
POSITIVE = (5, 6)
FIT = "fit-v1"
LUT = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)


def stamp(index):
    return round(index * CLOCK, 10)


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
    if driver < 1 or action < 1 or frame < 1:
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


def prepare(name, crc):
    raw = (BASE / "extra" / "3mdad-ir2" / name).read_bytes()
    if (zlib.crc32(raw) & 0xFFFFFFFF) != crc:
        raise ValueError("crc")
    image = cv2.imdecode(np.frombuffer(raw, np.uint8), cv2.IMREAD_UNCHANGED)
    if image is None or image.ndim != 2 or image.dtype != np.uint16:
        raise ValueError("image")
    grey = cv2.medianBlur((image >> 8).astype(np.uint8), 3)
    small = cv2.resize(grey, (256, 192), interpolation=cv2.INTER_AREA)
    return LUT[small]


def flags(values, count):
    return (
        isinstance(values, list)
        and len(values) == count
        and all(type(value) is bool for value in values)
    )


def masks(groups):
    rows = json.loads((OUT / "night-dev" / "coverage.json").read_text())
    if not isinstance(rows, list) or len(rows) != len(groups):
        raise ValueError("alignment")
    chosen = {}
    for row, ((driver, action), items) in zip(rows, groups.items(), strict=True):
        if not isinstance(row, dict) or set(row) != {"driver", "action", "raw", "sqrt"}:
            raise ValueError("alignment")
        if row["driver"] != driver or row["action"] != action:
            raise ValueError("alignment")
        if not flags(row["raw"], len(items)) or not flags(row["sqrt"], len(items)):
            raise ValueError("alignment")
        chosen[driver, action] = row["sqrt"]
    return chosen


def split_for(fold):
    drivers = range(1, DRIVERS + 1)
    held = [driver for driver in drivers if (driver - 1) % FOLDS == fold]
    train = [driver for driver in drivers if (driver - 1) % FOLDS != fold]
    return train, held


def check_fold(path):
    meta = json.loads(path.with_suffix(".json").read_text())
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    train, held = split_for(int(path.stem.split("-")[1]))
    if not isinstance(meta, dict) or meta.get("sha256") != digest:
        raise ValueError("sha256")
    if meta.get("train_drivers") != train or meta.get("heldout_drivers") != held:
        raise ValueError("split")


def session(path):
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])


def load_nets(dest):
    nets = []
    for fold in range(FOLDS):
        path = dest / f"fold-{fold}.onnx"
        check_fold(path)
        nets.append(session(path))
    return nets


def probability(logits):
    values = np.asarray(logits, np.float64).reshape(-1)
    if values.shape != (16,) or not np.isfinite(values).all():
        raise ValueError("logits")
    weights = np.exp(values - values.max())
    return float(weights[4:6].sum() / weights.sum())


def predict(net, frame):
    grey = (frame.astype(np.float32) / 255 - 0.45) / 0.225
    return probability(net.run(None, {"grey": grey[None, None]})[0])


def alerting(flag, value):
    phone = {"texting": flag, "p_texting": value}
    return "phone texting" in decide(phone=phone).reasons


def decide_clip(net, frames, valid):
    state = Texting(high=HIGH, low=LOW, dwell=DWELL)
    scores, starts, on = [], [], False
    for index, (frame, ok) in enumerate(zip(frames, valid, strict=True)):
        now_s = stamp(index)
        if not ok:
            flag, value = state.step(now_s, False)
            if flag is not False or value is not None:
                raise ValueError("invalid")
            scores.append(None)
        else:
            prob = predict(net, frame)
            flag, value = state.step(now_s, True, (now_s, prob, True))
            scores.append(prob)
        now = alerting(flag, value)
        if now and not on:
            starts.append(index)
        on = now
    return scores, starts


def p95(values):
    if not values:
        return None
    ordered = sorted(values)
    return ordered[ceil(len(ordered) * 0.95) - 1]


def metrics(rows):
    hits, offsets = [], []
    false_starts = negative_clips = negative_ticks = positives = 0
    for row in rows:
        if row["positive"]:
            positives += 1
            if row["starts"]:
                index = row["starts"][0]
                hits.append(stamp(index))
                offsets.append(index * STEP)
        else:
            negative_clips += 1
            negative_ticks += row["ticks"]
            false_starts += len(row["starts"])
    seconds = negative_ticks * CLOCK
    return {
        "fresh_hits": len(hits),
        "positives": positives,
        "misses": positives - len(hits),
        "false_starts": false_starts,
        "negative_clips": negative_clips,
        "negative_ticks": negative_ticks,
        "false_per_hour": false_starts / (seconds / 3600) if seconds else None,
        "median_frame_offset": median(offsets) if offsets else None,
        "p95_frame_offset": p95(offsets),
        "median_seconds": round(median(hits), 10) if hits else None,
        "p95_seconds": None if p95(hits) is None else round(p95(hits), 10),
    }


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(payload))
    temporary.replace(path)


def run():
    cv2.setNumThreads(1)
    groups = manifest()
    valid = masks(groups)
    dest = OUT / "night-dev" / FIT
    nets = load_nets(dest)
    scores_path = dest / "scores.json"
    metrics_path = dest / "metrics.json"
    if metrics_path.exists():
        metrics_path.unlink()
    saved = []
    for (driver, action), items in groups.items():
        frames = [prepare(name, crc) for _, _, _, name, crc in items]
        scores, starts = decide_clip(nets[(driver - 1) % FOLDS], frames, valid[driver, action])
        del frames
        saved.append(
            {
                "driver": driver,
                "action": action,
                "positive": action in POSITIVE,
                "scores": scores,
                "starts": starts,
                "ticks": len(scores),
            }
        )
        save(scores_path, saved)
    report = metrics(saved)
    save(metrics_path, report)
    print(report["fresh_hits"], report["positives"], report["false_starts"], flush=True)
    return report


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    return run()


if __name__ == "__main__":
    main()
