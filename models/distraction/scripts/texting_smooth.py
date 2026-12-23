"""Val-only causal EMA search. Filter never sees labels. Fusion onsets stay in evaluate."""

import argparse
import hashlib
import json
from math import isfinite

import numpy as np
from texting_raw import targets
from texting_wide_data import OUT, records
from texting_wide_eval import evaluate

ALPHAS = (0.25, 0.5, 1.0)
THRESHOLDS = tuple(round(0.10 + 0.05 * i, 2) for i in range(16))
DWELLS = (0.39, 0.79, 1.19, 1.59, 1.99)
GAP = 0.25
TOP = 8


def ema(t, p, valid, alpha):
    """Causal EMA on probabilities. Full reset on invalid, gap > 0.25 s, nonmonotonic."""
    if not 0 < alpha <= 1:
        raise ValueError("alpha")
    t = np.asarray(t, dtype=float)
    p = np.asarray(p, dtype=float)
    valid = np.asarray(valid, dtype=bool)
    if t.shape != p.shape or t.shape != valid.shape:
        raise ValueError("shape")
    out = np.empty(len(t), dtype=float)
    state = last = None
    for i in range(len(t)):
        ti, pi = float(t[i]), float(p[i])
        ok = bool(valid[i]) and isfinite(ti) and isfinite(pi)
        if (not ok) or (last is not None and (ti <= last or ti - last > GAP)):
            state = None
        if not ok:
            out[i] = pi if isfinite(pi) else 0.0
            last = ti if isfinite(ti) else None
            continue
        state = pi if state is None else alpha * pi + (1.0 - alpha) * state
        out[i] = state
        last = ti
    return out


def apply(data, alpha):
    return [(v, t, ema(t, p, valid, alpha), valid) for v, t, p, valid in data]


def model_digest(out):
    digest = hashlib.sha256((out / "mirror.onnx").read_bytes()).hexdigest()
    if digest != json.loads((out / "export.json").read_text())["sha256"]:
        raise ValueError("model drift")
    return digest


def load_val(out, videos):
    digest = model_digest(out)
    data = []
    for i, v in enumerate(videos):
        with (
            np.load(out / f"val-{i}-{digest[:16]}.npz") as scored,
            np.load(out / f"val-mask-{i}.npz") as mask,
        ):
            if mask["backend"].item() != "litert":
                raise ValueError("mask backend")
            if (
                scored["source"].item() != v["file"]
                or mask["source"].item() != v["file"]
                or not np.array_equal(scored["t"], mask["time"])
            ):
                raise ValueError("clock mismatch")
            data.append((v, scored["t"].copy(), scored["p"].copy(), mask["valid"] & scored["good"]))
    return data


def starts(t, p, valid, high, dwell):
    t = np.asarray(t, dtype=float)
    hot = np.asarray(valid, dtype=bool) & (np.asarray(p, dtype=float) >= high)
    found, began, armed, prev = [], None, False, None
    for i, (ti, on) in enumerate(zip(t, hot, strict=True)):
        if prev is not None and (ti <= prev or ti - prev > GAP):
            began, armed = None, False
        prev = ti
        if not on:
            began, armed = None, False
            continue
        if began is None:
            began = ti
        if not armed and ti - began >= dwell:
            found.append(i)
            armed = True
    return found


def proxy(data, high, dwell):
    pos = hits = within = fa = 0
    hours = 0.0
    for v, t, p, valid in data:
        fired = starts(t, p, valid, high, dwell)
        assignment = targets(v["events"], t)
        for i, (a, b, c) in enumerate(v["events"]):
            positive = c in (5, 6)
            keep = assignment == i
            if not positive and (b - a > 35 or not keep.any()):
                continue
            hit = [k for k in fired if keep[k]]
            if positive:
                pos += 1
                hits += int(bool(hit))
                within += int(bool(hit) and t[hit[0]] - a <= 1)
            else:
                fa += len(hit)
                hours += float(keep.sum() / 5) / 3600
    recall = hits / pos if pos else 0.0
    late = within / pos if pos else 0.0
    rate = fa / hours if hours else 0.0
    return (-late, -recall, rate, -hits)


def rank_key(report):
    stats = report["stats"]
    per = stats["per_hour"]
    return (
        -(stats["within_one_s"] or 0.0),
        -(stats["recall"] or 0.0),
        per if per is not None else 0.0,
        -(stats["hits"] or 0),
    )


def search(data):
    ranked = []
    smoothed = {alpha: apply(data, alpha) for alpha in ALPHAS}
    for alpha, series in smoothed.items():
        for high in THRESHOLDS:
            for dwell in DWELLS:
                ranked.append((proxy(series, high, dwell), alpha, high, dwell))
    ranked.sort()
    exact = []
    for _, alpha, high, dwell in ranked[:TOP]:
        row = evaluate("val", smoothed[alpha], high, dwell)
        row["alpha"] = alpha
        exact.append(row)
    exact.sort(key=rank_key)
    return dict(
        split="val",
        alphas=list(ALPHAS),
        thresholds=list(THRESHOLDS),
        dwells=list(DWELLS),
        top=TOP,
        exact=exact,
        best=exact[0] if exact else None,
    )


def run(out=OUT):
    report = search(load_val(out, records("val")))
    (out / "val-smooth.json").write_text(json.dumps(report, indent=2))
    return report


if __name__ == "__main__":
    argparse.ArgumentParser(description=__doc__).parse_args()
    run()
