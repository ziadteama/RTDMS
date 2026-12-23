"""Actuator-free fusion replay on complete, independent, single-label intervals."""

from math import ceil
from statistics import median

from dms_fusion import decide


def replay(ticks, start, end, positive):
    """Ticks include pre-roll. Keep every tick, even while the detector is unavailable."""
    if not start < end or type(positive) is not bool:
        raise ValueError("need known interval and class")
    on = False
    prev = -float("inf")
    first = None
    n = 0
    seen = 0
    available = 0
    for t, flag, p in ticks:
        if not prev < t:
            raise ValueError("nonmonotonic replay")
        prev = t
        if t >= end:
            break
        if flag and p is None:
            raise ValueError("invalid alert")
        decision = decide(phone={"texting": flag, "p_texting": p})
        current = "phone texting" in decision.reasons
        if t >= start:
            if current and (not on or (not seen and not positive)):
                n += 1
                if first is None:
                    first = t - start
            seen += 1
            available += int(p is not None)
        on = current
    return dict(
        positive=positive,
        duration=end - start,
        alerts=n,
        delay=first,
        ticks=seen,
        available=available,
    )


def summarize(rows):
    pos = [r for r in rows if r["positive"]]
    neg = [r for r in rows if not r["positive"]]
    hours = sum(r["duration"] for r in neg) / 3600
    hits = [r["delay"] for r in pos if r["delay"] is not None]
    fa = sum(r["alerts"] for r in neg)
    total = sum(r["ticks"] for r in rows)
    return dict(
        positives=len(pos),
        hits=len(hits),
        misses=len(pos) - len(hits),
        recall=len(hits) / len(pos) if pos else None,
        within_one_s=sum(d <= 1 for d in hits) / len(pos) if pos else None,
        median_seconds=median(hits) if hits else None,
        p95_seconds=sorted(hits)[ceil(len(hits) * 0.95) - 1] if hits else None,
        negative_hours=hours,
        false_alarms=fa,
        per_hour=fa / hours if hours else None,
        available_ticks=sum(r["available"] for r in rows) / total if total else None,
    )
