"""Offline timing replay. Development set, action-label proxy, not possession truth."""

import json
import sys
from collections import deque
from itertools import product
from math import ceil, isfinite

import numpy as np
from dms_fusion import decide
from texting_events import summarize
from texting_grip import ROOT
from texting_grip_eval import paired
from texting_raw import targets
from texting_wide_data import OUT, records

from rtdms_distraction.texting import Texting

RATE = 5
POSITIVE = (2, 3, 5, 6)
CALLS, TEXTING = (2, 3), (5, 6)
RULE = "best = max hits subject to per_hour <= 10; tie -> lower median delay"
LABEL = "development-set, action-label proxy, not possession truth, not independent"


class Window:
    """Causal accumulator over valid ticks. mode: reset | hold. Invalid tick -> (False, None)."""

    def __init__(self, width, frac, high, mode, gap=1.0):
        if mode not in ("reset", "hold"):
            raise ValueError("mode")
        self.width, self.frac, self.high, self.mode, self.gap = width, frac, high, mode, gap
        self.need = ceil(0.5 * width * RATE)
        self.ticks = deque()
        self.on = False
        self.clock = None
        self.seen = None

    def clear(self):
        self.ticks.clear()
        self.on = False
        self.seen = None

    def step(self, now, valid, p=None):
        if not isfinite(now) or (self.clock is not None and now <= self.clock):
            raise ValueError("nonmonotonic time")
        self.clock = now
        if not valid:
            if self.mode == "reset" or self.seen is None or now - self.seen > self.gap:
                self.clear()
            return False, None
        self.seen = now
        self.ticks.append((now, p >= self.high))
        while self.ticks[0][0] <= now - self.width:
            self.ticks.popleft()
        n = len(self.ticks)
        share = sum(h for _, h in self.ticks) / n
        if self.on:
            self.on = share >= self.frac / 2
        else:
            self.on = n >= self.need and share >= self.frac
        return self.on, float(p)


def control():
    state = Texting(high=0.25, low=0.15, dwell=0.39)

    def step(now, valid, p):
        return state.step(now, valid, (now, p, True) if valid else None)

    return step


def fresh_onsets(t, p, valid, make):
    step = make()
    active = False
    out = []
    for s, q, ok in zip(t, p, valid, strict=True):
        flag, value = step(float(s), bool(ok), float(q))
        now = "phone texting" in decide(phone={"texting": flag, "p_texting": value}).reasons
        out.append(now and not active)
        active = now
    return np.array(out)


def events(v, t, p, valid, make):
    fresh = fresh_onsets(t, p, valid, make)
    ids = targets(v["events"], t)
    for k, (a, b, label) in enumerate(v["events"]):
        keep = ids == k
        hits = t[keep & fresh]
        yield dict(
            positive=label in POSITIVE,
            alerts=len(hits),
            delay=float(hits[0] - a) if len(hits) else None,
            ticks=int(keep.sum()),
            duration=float(keep.sum() / RATE),
            available=int((valid & keep).sum()),
            label=label,
            length=float(b - a),
        )


def load():
    for i, v in enumerate(records("val")):
        with np.load(ROOT / f"val-{i}.npz") as z:
            if z["source"].item() != v["file"]:
                raise ValueError("source drift")
            p, ok = paired(z["p"], z["gap"], z["valid"])["phone"]
            yield v, z["t"], p, ok


def report(rows, width=None):
    out = summarize(rows)
    for name, ids in (("calls", CALLS), ("texting", TEXTING)):
        sub = [r for r in rows if r["label"] in ids]
        out[name] = [sum(r["alerts"] > 0 for r in sub), len(sub)]
    short = sum(1 for r in rows if r["positive"] and width and r["length"] < width)
    pos = out["positives"]
    out["unattainable"] = short
    out["attainable_recall"] = out["hits"] / (pos - short) if pos > short else None
    return out


def replay(data):
    configs = {"control": (None, control)}
    for mode, w, f, h in product(("reset", "hold"), (1, 2, 3, 5), (0.6, 0.8), (0.25, 0.4)):
        configs[f"{mode}|W{w}|f{f}|h{h}"] = (
            dict(variant=mode, W=w, f=f, high=h),
            lambda w=w, f=f, h=h, mode=mode: Window(w, f, h, mode).step,
        )
    rows = {}
    for name, (meta, make) in configs.items():
        got = [r for v, t, p, ok in data for r in events(v, t, p, ok, make)]
        rows[name] = dict(meta or dict(variant="control"), **report(got, meta and meta["W"]))
    return rows


def choose(rows):
    ok = [(k, r) for k, r in rows.items() if k != "control" and r["per_hour"] <= 10]

    def key(kr):
        med = kr[1]["median_seconds"]
        return -kr[1]["hits"], 1e9 if med is None else med

    return sorted(ok, key=key)


def audit(data):
    """Face-invalid fractions over event ticks and control misses."""
    tick = {"calls": [0, 0], "texting": [0, 0], "negative": [0, 0]}
    high = [0, 0]
    misses = []
    for v, t, p, ok in data:
        ids = targets(v["events"], t)
        got = list(events(v, t, p, ok, control))
        for k, (_, _, label) in enumerate(v["events"]):
            keep = ids == k
            group = "calls" if label in CALLS else "texting" if label in TEXTING else "negative"
            tick[group][0] += int((~ok & keep).sum())
            tick[group][1] += int(keep.sum())
            if label in POSITIVE and got[k]["alerts"] == 0:
                misses.append(keep.any() and float((~ok & keep).sum() / keep.sum()))
        hi = p >= 0.25
        high[0] += int((hi & ~ok).sum())
        high[1] += int(hi.sum())
    return dict(
        invalid_tick_fraction={k: a / b if b else None for k, (a, b) in tick.items()},
        invalid_tick_counts=tick,
        high_p_invalid_fraction=high[0] / high[1],
        high_p_counts=high,
        control_misses=len(misses),
        control_misses_ge_half_invalid=sum(m >= 0.5 for m in misses),
        label=LABEL,
    )


def main():
    data = list(load())
    rows = replay(data)
    ref = rows["control"]
    if (ref["hits"], ref["false_alarms"]) != (39, 30):
        print("CONTROL MISMATCH", ref["hits"], ref["false_alarms"])
        sys.exit(1)
    out = OUT / "timing-v1"
    out.mkdir(exist_ok=True)
    ranked = choose(rows)
    grid = dict(rule=RULE, label=LABEL, best=ranked[0][0] if ranked else None, rows=rows)
    (out / "grid.json").write_text(json.dumps(grid, indent=2, allow_nan=False, default=int))
    text = json.dumps(audit(data), indent=2, allow_nan=False, default=int)
    (out / "invalid-audit.json").write_text(text)
    print("control ok", ref["hits"], ref["false_alarms"], "best", grid["best"])


if __name__ == "__main__":
    main()
