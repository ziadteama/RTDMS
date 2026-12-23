"""Offline paired Night IR2 score comparison. No inference. Fusion owns alerts."""

import argparse
import json
from math import ceil, isfinite

import texting_night_eval as night
from texting_wide_data import OUT

from rtdms_distraction.texting import Texting

FIT = night.FIT
AUX = "aux-v1"
FPS = 30
SCORE_KEYS = {"driver", "action", "positive", "scores", "starts", "ticks"}
DURATION_KEYS = {"driver", "action", "frames"}


def expected():
    drivers = range(1, night.DRIVERS + 1)
    actions = range(1, night.ACTIONS + 1)
    return {(driver, action) for driver in drivers for action in actions}


def score_ok(value):
    if value is None:
        return True
    if type(value) is bool or type(value) not in (int, float):
        return False
    return 0 <= value <= 1 and isfinite(value)


def starts_ok(values):
    return isinstance(values, list) and all(type(value) is int and value >= 0 for value in values)


def replay(scores):
    state = Texting(high=night.HIGH, low=night.LOW, dwell=night.DWELL)
    starts, on = [], False
    for index, score in enumerate(scores):
        now_s = night.stamp(index)
        if score is None:
            flag, value = state.step(now_s, False)
            if flag is not False or value is not None:
                raise ValueError("invalid")
        else:
            flag, value = state.step(now_s, True, (now_s, float(score), True))
        now = night.alerting(flag, value)
        if now and not on:
            starts.append(index)
        on = now
    return starts


def index_rows(rows, keys, label):
    if not isinstance(rows, list) or len(rows) != night.DRIVERS * night.ACTIONS:
        raise ValueError("groups")
    chosen = {}
    for row in rows:
        if not isinstance(row, dict) or set(row) != keys:
            raise ValueError(label)
        driver = night.need_int(row["driver"], "driver")
        action = night.need_int(row["action"], "action")
        key = (driver, action)
        if key in chosen:
            raise ValueError("groups")
        chosen[key] = row
    if set(chosen) != expected():
        raise ValueError("groups")
    return chosen


def load_durations(path):
    rows = index_rows(json.loads(path.read_text()), DURATION_KEYS, "duration")
    frames = {}
    for key, row in rows.items():
        count = night.need_int(row["frames"], "frames")
        if count < 1:
            raise ValueError("frames")
        frames[key] = count
    return frames


def load_scores(path, frames):
    rows = index_rows(json.loads(path.read_text()), SCORE_KEYS, "scores")
    parsed = {}
    for key, row in rows.items():
        driver, action = key
        ticks = night.need_int(row["ticks"], "ticks")
        scores = row["scores"]
        if type(row["positive"]) is not bool or row["positive"] is not (action in night.POSITIVE):
            raise ValueError("positive")
        if ticks != ceil(frames[key] / night.STEP):
            raise ValueError("ticks")
        if not isinstance(scores, list) or len(scores) != ticks:
            raise ValueError("ticks")
        if not all(score_ok(score) for score in scores):
            raise ValueError("score")
        if not starts_ok(row["starts"]):
            raise ValueError("starts")
        found = replay(scores)
        if found != row["starts"]:
            raise ValueError("starts")
        parsed[key] = {
            "driver": driver,
            "action": action,
            "positive": row["positive"],
            "scores": scores,
            "starts": found,
            "ticks": ticks,
            "frames": frames[key],
        }
    return parsed


def mask(row):
    return [score is None for score in row["scores"]]


def report_for(rows, frames):
    packed = [rows[key] for key in sorted(rows)]
    report = night.metrics(packed)
    negative_frames = sum(frames[key] for key, row in rows.items() if not row["positive"])
    seconds = negative_frames / FPS
    report["negative_frames"] = negative_frames
    report["estimated_negative_hours"] = seconds / 3600
    report["assumed_source_fps"] = FPS
    report["false_per_hour"] = report["false_starts"] / (seconds / 3600) if seconds else None
    return report


def false_counts(rows):
    counts = {str(action): 0 for action in range(1, night.ACTIONS + 1)}
    for row in rows.values():
        if not row["positive"]:
            counts[str(row["action"])] += len(row["starts"])
    return counts


def paired_hits(fit, aux):
    gains, losses = [], []
    for key in sorted(fit):
        if not fit[key]["positive"]:
            continue
        fit_hit = bool(fit[key]["starts"])
        aux_hit = bool(aux[key]["starts"])
        item = {"driver": key[0], "action": key[1]}
        if aux_hit and not fit_hit:
            gains.append(item)
        elif fit_hit and not aux_hit:
            losses.append(item)
    return gains, losses


def run():
    dest = OUT / "night-dev"
    frames = load_durations(dest / "durations.json")
    fit = load_scores(dest / FIT / "scores.json", frames)
    aux = load_scores(dest / AUX / "scores.json", frames)
    for key in expected():
        if mask(fit[key]) != mask(aux[key]) or fit[key]["ticks"] != aux[key]["ticks"]:
            raise ValueError("mask")
    gains, losses = paired_hits(fit, aux)
    payload = {
        FIT: report_for(fit, frames),
        AUX: report_for(aux, frames),
        "gains": gains,
        "losses": losses,
        "false_counts": {FIT: false_counts(fit), AUX: false_counts(aux)},
    }
    night.save(dest / AUX / "paired.json", payload)
    return payload


def main(argv=None):
    argparse.ArgumentParser(description=__doc__).parse_args(argv)
    return run()


if __name__ == "__main__":
    main()
