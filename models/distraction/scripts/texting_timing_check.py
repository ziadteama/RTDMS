"""Cooldown + driver-split check over the timing-v1 replay. Development set, not independent."""

import json
from itertools import product

import numpy as np
from dms_fusion import decide
from texting_raw import targets
from texting_timing import (
    LABEL,
    POSITIVE,
    RATE,
    RULE,
    Window,
    control,
    load,
    report,
)
from texting_wide_data import OUT

COOLDOWNS = (0, 3, 5, 10)


def flags(t, p, valid, make):
    """Per-tick 'phone texting' flag after decide(); False on invalid ticks stays False."""
    step = make()
    out = []
    for s, q, ok in zip(t, p, valid, strict=True):
        flag, value = step(float(s), bool(ok), float(q))
        out.append("phone texting" in decide(phone={"texting": flag, "p_texting": value}).reasons)
    return np.array(out, dtype=bool)


def onsets(on, t, cooldown):
    """Fresh-onset mask. An onset within `cooldown` s of the last on tick continues the episode."""
    out = np.zeros(len(on), dtype=bool)
    active, last = False, None
    for i, now in enumerate(on):
        if now:
            if not active and (last is None or float(t[i]) - last > cooldown):
                out[i] = True
            last = float(t[i])
        active = bool(now)
    return out


def event_rows(v, t, ok, fresh):
    ids = targets(v["events"], t)
    for k, (a, b, label) in enumerate(v["events"]):
        keep = ids == k
        hits = t[keep & fresh]
        yield dict(
            driver=v["driver"],
            positive=label in POSITIVE,
            alerts=len(hits),
            delay=float(hits[0] - a) if len(hits) else None,
            ticks=int(keep.sum()),
            duration=float(keep.sum() / RATE),
            available=int((ok & keep).sum()),
            label=label,
            length=float(b - a),
        )


def configs():
    yield "control", None, control
    for mode, w, f, h in product(("reset", "hold"), (1, 2, 3, 5), (0.6, 0.8), (0.25, 0.4)):
        meta = dict(variant=mode, W=w, f=f, high=h)
        yield f"{mode}|W{w}|f{f}|h{h}", meta, lambda w=w, f=f, h=h, m=mode: Window(w, f, h, m).step


def grid(data):
    """name|C -> (meta, rows with driver key)."""
    out = {}
    for name, meta, make in configs():
        seqs = [(v, t, ok, flags(t, p, ok, make)) for v, t, p, ok in data]
        for c in COOLDOWNS:
            rows = [r for v, t, ok, on in seqs for r in event_rows(v, t, ok, onsets(on, t, c))]
            out[f"{name}|C{c}"] = (dict(meta or dict(variant="control"), C=c), rows)
    return out


def metrics(meta, rows):
    return dict(meta, **report(rows, meta.get("W")))


def rank(table):
    ok = [(k, r) for k, r in table.items() if r["variant"] != "control" and r["per_hour"] <= 10]
    return sorted(ok, key=lambda kr: (-kr[1]["hits"], _med(kr[1])))


def _med(r):
    return 1e9 if r["median_seconds"] is None else r["median_seconds"]


def halves(drivers):
    ids = sorted(set(drivers))
    return ids[0::2], ids[1::2]


def split(g, drivers):
    a, b = halves(drivers)
    out = dict(rule=RULE, halves=dict(A=a, B=b), label=LABEL, directions={})
    for name, pick, test in (("A->B", a, b), ("B->A", b, a)):
        on = lambda rows, d: [r for r in rows if r["driver"] in d]  # noqa: E731
        tab = {k: metrics(m, on(r, pick)) for k, (m, r) in g.items()}
        ranked = rank(tab)
        best = ranked[0][0] if ranked else None
        ctl = "control|C0"
        out["directions"][name] = dict(
            chosen=best,
            choose_half=tab[best] if best else None,
            test=metrics(*(g[best][0], on(g[best][1], test))) if best else None,
            test_control=metrics(g[ctl][0], on(g[ctl][1], test)),
        )
    return out


def main():
    data = list(load())
    g = grid(data)
    table = {k: metrics(m, r) for k, (m, r) in g.items()}
    if (table["control|C0"]["hits"], table["control|C0"]["false_alarms"]) != (39, 30):
        raise SystemExit("CONTROL MISMATCH")
    out = OUT / "timing-v2"
    out.mkdir(exist_ok=True)
    ranked = rank(table)
    cool = dict(rule=RULE, label=LABEL, ranked=[k for k, _ in ranked], rows=table)
    (out / "cooldown.json").write_text(json.dumps(cool, indent=2, allow_nan=False, default=int))
    drivers = [v["driver"] for v, *_ in data]
    sp = split(g, drivers)
    (out / "split.json").write_text(json.dumps(sp, indent=2, allow_nan=False, default=int))
    print("control", table["control|C0"]["hits"], table["control|C0"]["false_alarms"])
    for k, r in ranked[:5]:
        print(k, r["hits"], r["calls"], r["texting"], r["false_alarms"])
    for d, x in sp["directions"].items():
        print(d, x["chosen"], x["test"]["hits"], x["test"]["positives"], x["test"]["per_hour"],
              "| ctl", x["test_control"]["hits"], x["test_control"]["per_hour"])


if __name__ == "__main__":
    main()

