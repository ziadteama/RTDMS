"""Score eating-detector flag onsets against labelled spans (rule fixed before training)."""

import math

import numpy as np

Span = tuple[float, float]
Z95 = 1.959963984540054


def _union(spans: list[Span], max_gap: float = 0.0) -> list[Span]:
    """Merge spans that overlap or whose gap is below max_gap."""
    out: list[Span] = []
    for a, b in sorted((a, b) for a, b in spans):  # spans from JSON are lists
        if out and (a <= out[-1][1] or a - out[-1][1] < max_gap):
            out[-1] = (out[-1][0], max(out[-1][1], b))
        else:
            out.append((a, b))
    return out


def _inside(t: float, spans: list[Span]) -> bool:
    return any(a <= t <= b for a, b in spans)


def _wilson(k: int, n: int) -> tuple[float, float]:
    """95% Wilson score interval for k of n, n > 0."""
    p, z2 = k / n, Z95**2
    mid = p + z2 / (2 * n)
    half = Z95 * math.sqrt(p * (1 - p) / n + z2 / (4 * n * n))
    return max(0.0, (mid - half) / (1 + z2 / n)), min(1.0, (mid + half) / (1 + z2 / n))


def _poisson_mu(k: int, cdf: float) -> float:
    """Mean mu at which P(X <= k) equals cdf, by bisection (the chi-square quantile)."""
    i = np.arange(k + 1)
    log_fact = np.array([math.lgamma(n + 1) for n in range(k + 1)])
    lo, hi = 0.0, k + 10 * math.sqrt(k + 1) + 10
    for _ in range(100):
        mu = (lo + hi) / 2
        # log terms: exp(-mu) alone underflows for a few hundred counts
        if np.exp(i * math.log(mu) - mu - log_fact).sum() > cdf:
            lo = mu
        else:
            hi = mu
    return (lo + hi) / 2


def score(videos: list[dict]) -> dict:
    """Pool videos and score them.

    Eating spans with a gap < 10 s are one event; an onset in [a-1, b+3] catches it (once).
    Onsets in ignore spans (outside event windows) are dropped; every other one is a false
    alarm. False-alarm hours exclude the union of event windows and ignore spans.
    """
    events = false_alarms = 0
    seconds = 0.0
    delays: list[float] = []
    labels: dict[str, int] = {}
    missed: list[tuple[str, float, float]] = []

    for v in videos:
        merged = _union(v["eat"], max_gap=10)
        windows = [(a - 1, b + 3) for a, b in merged]
        onsets = sorted(v["onsets"])
        events += len(merged)
        for (a, b), (start, end) in zip(merged, windows):
            hit = next((t for t in onsets if start <= t <= end), None)
            if hit is None:
                missed.append((v["name"], a, b))
            else:
                delays.append(hit - a)

        for t in onsets:
            if _inside(t, windows) or _inside(t, v["ignore"]):
                continue
            false_alarms += 1
            label = next((name for a, b, name in v["other"] if a <= t <= b), "unlabelled")
            labels[label] = labels.get(label, 0) + 1

        excluded = _union(windows + list(v["ignore"]))
        dur = v["duration"]
        seconds += dur - sum(max(0.0, min(b, dur) - max(a, 0.0)) for a, b in excluded)

    caught = len(delays)
    hours = seconds / 3600
    recall = caught / events if events else None
    precision = caught / (caught + false_alarms) if caught + false_alarms else None
    f1 = None
    if recall is not None and precision is not None:
        f1 = 2 * precision * recall / (precision + recall) if caught else 0.0
    recall_lo, recall_hi = _wilson(caught, events) if events else (None, None)

    rate = fa_lo = fa_hi = None
    if hours > 0:
        rate = false_alarms / hours
        fa_lo = _poisson_mu(false_alarms - 1, 0.975) / hours if false_alarms else 0.0
        fa_hi = _poisson_mu(false_alarms, 0.025) / hours

    return {
        "events": events, "caught": caught,
        "recall": recall, "recall_lo": recall_lo, "recall_hi": recall_hi,
        "false_alarms": false_alarms, "fa_hours": hours,
        "fa_per_h": rate, "fa_lo": fa_lo, "fa_hi": fa_hi,
        "precision": precision, "f1": f1,
        "delay_median": float(np.median(delays)) if delays else None,
        "fa_by_label": labels, "missed": missed,
    }


def by_driver(videos: list[dict]) -> dict[str, dict]:
    """score() applied to each driver's videos separately."""
    drivers = dict.fromkeys(v["driver"] for v in videos)
    return {d: score([v for v in videos if v["driver"] == d]) for d in drivers}
