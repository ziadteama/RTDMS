"""Separate boundary carry-ins from new alerts. Development timelines only."""

import json
from collections import Counter

import numpy as np
from dms_fusion import decide
from texting_mined_eval import cache_path, digest, read_cache
from texting_raw import targets
from texting_relative_eval import load_relative, matched, scores_for
from texting_select import load
from texting_wide_data import OUT, records
from texting_wide_eval import evaluate

from rtdms_distraction.texting import Texting


def counts(video, t, p, valid, high, dwell):
    state = Texting(high=high, low=0.6 * high, dwell=dwell)
    active = []
    for s, q, ok in zip(t, p, valid, strict=True):
        flag, value = state.step(float(s), bool(ok), (float(s), float(q), True))
        active.append(
            "phone texting" in decide(phone={"texting": flag, "p_texting": value}).reasons
        )
    active = np.asarray(active, bool)
    starts = active & ~np.r_[False, active[:-1]]
    index = targets(video["events"], t)
    total = Counter()
    for i, (_, _, label) in enumerate(video["events"]):
        k = np.flatnonzero(index == i)
        if not len(k) or label in (5, 6):
            continue
        prior = int(active[k[0]] and not starts[k[0]])
        fresh = int(starts[k].sum())
        total.update(
            carry=prior,
            fresh=fresh,
            affected=int(prior + fresh > 0),
            active_ticks=int(active[k].sum()),
            negative_ticks=len(k),
        )
        if label in (2, 3):
            total.update(call_carry=prior, call_fresh=fresh, call_ticks=int(active[k].sum()))
    return total


def mining():
    videos = records("train")
    with np.load(OUT / "oof-v1/hard.npz") as saved:
        assigned = saved["fold"]
        drivers = np.array([v["driver"] for v in videos])[saved["video_ids"]]
        if any(len(set(assigned[drivers == d])) != 1 for d in set(drivers)):
            raise ValueError("driver overlap")
        if len(set(zip(saved["video_ids"], saved["times"], strict=True))) != len(assigned):
            raise ValueError("duplicate timestamp")
        y = saved["labels"]
        pos = np.isin(y, [5, 6])
        return dict(
            drivers=len(set(drivers)),
            frames=len(y),
            folds=np.bincount(assigned).tolist(),
            hard_positive=int((pos & (saved["p"] <= 0.1)).sum()),
            hard_negative=int((~pos & (saved["p"] >= 0.15)).sum()),
        )


def run():
    data = load("val", "large")
    rel, mismatch = load_relative(data)
    common = matched(data, rel)
    variants = {
        key: scores_for(key, common, rel) for key in ("action", "gated", "relative", "support")
    }
    shas = {key: digest(key) for key in ("base", "mined")}
    variants.update(base=[], mined=[])
    for i, (v, t, _, mask) in enumerate(common):
        for key, p in zip(("base", "mined"), read_cache(cache_path(i), v, t, shas), strict=True):
            variants[key].append((v, t, p, mask))
    result = dict(mining=mining(), mask_mismatch=int(mismatch), variants={})
    for key, rows in variants.items():
        tally = Counter()
        for row in rows:
            tally.update(counts(*row, 0.25, 0.39))
        metrics = evaluate("val", rows, 0.25, 0.39)
        if tally["fresh"] + tally["carry"] != metrics["stats"]["false_alarms"]:
            raise ValueError("count mismatch")
        result["variants"][key] = dict(
            counts=dict(tally), coverage=metrics["stats"], fresh=metrics["strict_stats"]
        )
    (OUT / "mined-v1/audit.json").write_text(json.dumps(result, indent=2))


if __name__ == "__main__":
    run()
