"""Dense Night IR2 15 Hz face replay. Default writes masks. --model scores. No frames stored."""

import argparse
import json

import cv2
import texting_night_compare
import texting_night_coverage as coverage
import texting_night_eval as night
import texting_relative
import texting_wide_masks
from texting_wide_data import BASE, OUT

from rtdms_distraction.texting import Texting

DRIVERS = coverage.DRIVERS
ACTIONS = coverage.ACTIONS
STEP = 2
HZ = 15
SAMPLE = 3
MODELS = ("fit-v1", "aux-v1", "transfer-v1", "transfer-aux-v1")
LUT = coverage.LUT
MASK_KEYS = {"driver", "action", "valid"}


def stamp(index):
    return index / HZ


def prepare(name, crc):
    return LUT[coverage.decode(name, crc)]


def manifest():
    rows = json.loads((BASE / "extra" / "night-two.json").read_text())
    if not isinstance(rows, list) or not rows:
        raise ValueError("manifest")
    parsed = [coverage.parse_row(row) for row in rows]
    if parsed != sorted(parsed):
        raise ValueError("unsorted")
    groups = {}
    for item in parsed:
        groups.setdefault((item[0], item[1]), []).append(item)
    expected = {(d, a) for d in range(1, DRIVERS + 1) for a in range(1, ACTIONS + 1)}
    if set(groups) != expected:
        raise ValueError("groups")
    durations = texting_night_compare.load_durations(OUT / "night-dev" / "durations.json")
    for key, items in groups.items():
        frames = [item[2] for item in items]
        if frames != list(range(1, durations[key] + 1, STEP)):
            raise ValueError("frames")
    return groups


def track(frames):
    tracker = texting_relative.mesh()
    try:
        return [
            bool(texting_wide_masks.valid(tracker.process(frame, stamp(j))))
            for j, frame in enumerate(frames)
        ]
    finally:
        tracker.close()


def flags(values, count):
    return (
        isinstance(values, list)
        and len(values) == count
        and all(type(value) is bool for value in values)
    )


def load_masks(groups):
    rows = json.loads((OUT / "night-dev" / "dense-valid.json").read_text())
    if not isinstance(rows, list) or len(rows) != len(groups):
        raise ValueError("alignment")
    chosen = {}
    for row, ((driver, action), items) in zip(rows, groups.items(), strict=True):
        if not isinstance(row, dict) or set(row) != MASK_KEYS:
            raise ValueError("alignment")
        if row["driver"] != driver or row["action"] != action:
            raise ValueError("alignment")
        if not flags(row["valid"], len(items)):
            raise ValueError("alignment")
        chosen[driver, action] = row["valid"]
    return chosen


def decide_clip(net, frames, valid):
    state = Texting(high=night.HIGH, low=night.LOW, dwell=night.DWELL)
    scores, starts, on = [], [], False
    for index, (frame, ok) in enumerate(zip(frames, valid, strict=True)):
        now_s = stamp(index)
        if not ok:
            flag, value = state.step(now_s, False)
            if flag is not False or value is not None:
                raise ValueError("invalid")
            scores.append(None)
        elif index % SAMPLE:
            flag, value = state.step(now_s, True)
            scores.append(None)
        else:
            prob = night.predict(net, frame)
            flag, value = state.step(now_s, True, (now_s, prob, True))
            scores.append(prob)
        now = night.alerting(flag, value)
        if now and not on:
            starts.append(index)
        on = now
    return scores, starts


def save(path, payload):
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix(".part")
    temporary.write_text(json.dumps(payload))
    temporary.replace(path)


def run_masks():
    cv2.setNumThreads(1)
    groups = manifest()
    path = OUT / "night-dev" / "dense-valid.json"
    saved = []
    for (driver, action), items in groups.items():
        frames = [prepare(name, crc) for _d, _a, _f, name, crc in items]
        saved.append({"driver": driver, "action": action, "valid": track(frames)})
        del frames
        save(path, saved)
    return saved


def run_model(model):
    cv2.setNumThreads(1)
    groups = manifest()
    valid = load_masks(groups)
    dest = OUT / "night-dev" / model
    nets = night.load_nets(dest)
    path = dest / "dense.json"
    saved = []
    for (driver, action), items in groups.items():
        frames = [prepare(name, crc) for _d, _a, _f, name, crc in items]
        mask = valid[driver, action]
        scores, starts = decide_clip(nets[(driver - 1) % night.FOLDS], frames, mask)
        del frames
        saved.append(
            {
                "driver": driver,
                "action": action,
                "valid": list(mask),
                "scores": scores,
                "starts": starts,
            }
        )
        save(path, saved)
    return saved


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=MODELS)
    args = parser.parse_args(argv)
    if args.model is None:
        return run_masks()
    return run_model(args.model)


if __name__ == "__main__":
    main()
