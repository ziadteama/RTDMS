"""Possession-adjusted timing replay. Dev set, blind-reviewed frames, not independent."""

import csv
import json
from itertools import product
from statistics import median

import numpy as np
from texting_raw import targets
from texting_timing import (
    CALLS,
    POSITIVE,
    Window,
    control,
    events,
    load,
)
from texting_wide_data import BASE, OUT

LABELS = BASE / "labels-v3-syndd-val/labels.csv"
RULE = "best = max possession hits subject to negatives per_hour <= 10; tie -> lower median delay"
LABEL = "development-set, blind-reviewed frames, possession-adjusted, not independent"
CLASSES = ("possession", "no_possession", "unknown")


def read_labels(path=LABELS):
    with open(path, newline="") as f:
        return [dict(r, t=float(r["t"])) for r in csv.DictReader(f)]


def event_class(counts):
    """possession: >=1 held_phone. no_possession: >=1 frame, all no_phone. Else unknown."""
    if counts.get("held_phone", 0) >= 1:
        return "possession"
    n = sum(counts.values())
    if n and counts.get("no_phone", 0) == n:
        return "no_possession"
    return "unknown"


def map_frames(videos, frames):
    """frames -> {(video_index, event_index): {label: n}}. Half-open [a, b) like targets()."""
    index = {v["file"]: i for i, v in enumerate(videos)}
    out = {}
    for fr in frames:
        if fr["video"] not in index:
            raise ValueError("unknown video " + fr["video"])
        i = index[fr["video"]]
        k = int(targets(videos[i]["events"], np.array([fr["t"]]))[0])
        if k >= 0:
            slot = out.setdefault((i, k), {})
            slot[fr["label"]] = slot.get(fr["label"], 0) + 1
    return out


def classify(videos, frames):
    """Per call/texting event: class + reviewed frame counts. Keyed (video, event)."""
    seen = map_frames(videos, frames)
    out = {}
    for i, v in enumerate(videos):
        for k, (a, b, label) in enumerate(v["events"]):
            if label not in POSITIVE:
                continue
            counts = seen.get((i, k), {})
            out[(i, k)] = dict(
                video=v["file"],
                driver=v["driver"],
                start=a,
                end=b,
                label=label,
                kind="calls" if label in CALLS else "texting",
                frames=counts,
                cls=event_class(counts),
            )
    return out


def configs():
    yield "control", dict(variant="control"), control
    for mode, w, f, h in product(("reset", "hold"), (1, 2, 3, 5), (0.6, 0.8), (0.25, 0.4)):
        meta = dict(variant=mode, W=w, f=f, high=h)
        yield f"{mode}|W{w}|f{f}|h{h}", meta, lambda w=w, f=f, h=h, m=mode: Window(w, f, h, m).step


def score(data, info, make):
    """Aggregate one config. Event rows come from texting_timing.events (same replay)."""
    hit = {c: [0, 0] for c in CLASSES}
    kinds = {"calls": [0, 0], "texting": [0, 0]}
    delays, neg_alerts, neg_secs = [], 0, 0.0
    nop_alerts = nop_events = 0
    for i, (v, t, p, ok) in enumerate(data):
        for k, row in enumerate(events(v, t, p, ok, make)):
            if not row["positive"]:
                neg_alerts += row["alerts"]
                neg_secs += row["duration"]
                continue
            e = info[(i, k)]
            hit[e["cls"]][0] += row["alerts"] > 0
            hit[e["cls"]][1] += 1
            if e["cls"] == "possession":
                kinds[e["kind"]][0] += row["alerts"] > 0
                kinds[e["kind"]][1] += 1
                if row["delay"] is not None:
                    delays.append(row["delay"])
            if e["cls"] == "no_possession":
                nop_alerts += row["alerts"]
                nop_events += row["alerts"] > 0
    hours = neg_secs / 3600
    return dict(
        possession_hits=hit["possession"][0],
        possession_n=hit["possession"][1],
        recall=hit["possession"][0] / hit["possession"][1],
        calls=kinds["calls"],
        texting=kinds["texting"],
        false_starts=neg_alerts,
        negative_hours=hours,
        per_hour=neg_alerts / hours,
        no_possession_alerts=nop_alerts,
        no_possession_events_alerted=nop_events,
        no_possession_n=hit["no_possession"][1],
        unknown_hit=hit["unknown"],
        median_seconds=median(delays) if delays else None,
    )


def choose(rows):
    ok = [(k, r) for k, r in rows.items() if k != "control" and r["per_hour"] <= 10]
    big = 1e9
    return sorted(ok, key=lambda kr: (-kr[1]["possession_hits"], kr[1]["median_seconds"] or big))


def auc(pos, neg):
    """Pairwise AUC, ties count half."""
    if not len(pos) or not len(neg):
        return None
    a, b = np.asarray(pos)[:, None], np.asarray(neg)[None, :]
    return float(((a > b).sum() + 0.5 * (a == b).sum()) / (a.size * b.shape[1]))


def frame_scores(videos, data, frames):
    """Reviewed frame -> grip-v1 p at nearest tick."""
    index = {v["file"]: i for i, v in enumerate(videos)}
    out = []
    for fr in frames:
        _, t, p, _ = data[index[fr["video"]]]
        out.append((fr["label"], float(p[int(np.abs(t - fr["t"]).argmin())])))
    return out


def frame_auc(scored):
    held = [p for lab, p in scored if lab == "held_phone"]
    none = [p for lab, p in scored if lab == "no_phone"]
    rest = [p for lab, p in scored if lab != "held_phone"]
    return dict(
        held_n=len(held),
        no_phone_n=len(none),
        auc_held_vs_no_phone=auc(held, none),
        auc_held_vs_all_other=auc(held, rest),
    )


def main():
    data = list(load())
    videos = [d[0] for d in data]
    frames = read_labels()
    info = classify(videos, frames)
    rows = {}
    for name, meta, make in configs():
        rows[name] = dict(meta, **score(data, info, make))
    out = OUT / "timing-v3"
    out.mkdir(exist_ok=True)
    ranked = choose(rows)
    counts = {c: {"calls": 0, "texting": 0} for c in CLASSES}
    for e in info.values():
        counts[e["cls"]][e["kind"]] += 1
    grid = dict(
        rule=RULE,
        label=LABEL,
        best=ranked[0][0] if ranked else None,
        class_counts=counts,
        ranked=[k for k, _ in ranked],
        frame_auc=frame_auc(frame_scores(videos, data, frames)),
        rows=rows,
    )
    (out / "grid.json").write_text(json.dumps(grid, indent=2, allow_nan=False, default=int))
    ev = [dict(e, video_index=i, event_index=k) for (i, k), e in info.items()]
    (out / "events.json").write_text(json.dumps(ev, indent=2, allow_nan=False, default=int))
    print(json.dumps(dict(counts=counts, best=grid["best"], auc=grid["frame_auc"])))


if __name__ == "__main__":
    main()
