"""Shared paths, the frozen clip lists and the one scoring rule used by every model.

Clip list (frozen): SynDD rear-view (mirror) segments of the 10 test drivers (configs/syndd_split.json)
whose label is in SYNDD_MAP, scored on the UNTRIMMED annotation window [start, end]. 3MDAD-test
(15 subjects, splits/3mdad.json) and DAD (Tester1/10/11 front_IR) clip windows are the clip
folders, exactly as in action_v1/src/evaluate_v2.py and ir_eval.py. Clip ids follow
evaluate.syndd_windows (`<video stem>_<k:03d>`), so cached rows of other scripts line up.

Counting rule (every model, every behaviour): an alert ONSET inside [s, e] of a clip counts for
that clip; an alert already on at s counts once for a positive clip (evaluate_v2.clip_onsets), and
for a negative clip counts as a false alarm when it stays on more than 1 s into the clip (added
here: with onsets only, a model whose alert never switches off scored a perfect table).
  TP = positive clips with >= 1 onset of the behaviour's alert
  FN = positive clips with none
  FP = negative clips with >= 1 onset (clip level); TN = negative clips with none
  false alarms = all onsets in negative clips (events, not clips)
  false alarms / h = false alarms / hours of ALL clips of that table (positives included)
  precision = TP / (TP + FP), recall = TP / (TP + FN), accuracy = (TP + TN) / clips
"""
from __future__ import annotations

import csv
import json
import sys
from collections import defaultdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
DIST = HERE.parents[2]                      # worktree models/distraction (code + shipped models)
MAIN = Path(r"C:\Users\youss\projects\RTDMS\models\distraction")  # gitignored weights live here
HELD_OBJ = Path(r"C:\Users\youss\projects\RTDMS-held-object\models\distraction\action_v1\_held_data")
DATA = Path("D:/rtdms-data")
A = DATA / "action_v1"
CACHE = DATA / "fair_eval"                  # per-frame model outputs (not committed)
OUT = HERE / "out"

for p in (DIST / "src", DIST / "scripts", DIST / "experiments", DIST / "action_v1" / "src"):
    if str(p) not in sys.path:
        sys.path.append(str(p))

SYNDD_MAP = {"normal": "normal", "drinking": "drinking", "phone_right_ear": "call",
             "phone_left_ear": "call", "phone_in_hand": "texting", "eating": "eating",
             "neg_hand_on_head": "hand_on_face", "neg_yawning": "hand_on_face",
             "neg_reaching": "other", "neg_control_panel": "other", "neg_talking": "other",
             "neg_singing": "other"}


def syndd_split():
    return json.loads((DIST / "configs" / "syndd_split.json").read_text())


def syndd_clips(split="test", frozen=True):
    """[dict(clip, ds, video, stem, driver, cls, label, s, e)] for one SynDD split. frozen=True keeps
    the clips that have rows in action_v1/data/v2/syndd.csv (test: 276 of 280; the 4 left out are
    three 1.0 s annotation slips and one clip with no face crop), i.e. the 276-clip set of the
    Task 6 report."""
    clips = _syndd_clips(split)
    if frozen:
        have = {r["clip"] for r in rows_v2("syndd", split)}
        clips = [c for c in clips if c["clip"] in have]
    return clips


def _syndd_clips(split):
    from rtdms_distraction import datasets as D

    sp = syndd_split()
    by = defaultdict(list)
    for s in D.syndd(DATA / "public/syndd/A1"):
        if s.label in SYNDD_MAP:
            by[str(s.video)].append(s)
    out = []
    for v, segs in by.items():
        for k, s in enumerate(segs):
            if sp.get(s.driver) != split:
                continue
            out.append(dict(clip=f"{Path(v).stem}_{k:03d}", ds="syndd", video=v, stem=Path(v).stem,
                            driver=s.driver, cls=SYNDD_MAP[s.label], label=s.label,
                            s=float(s.start_s), e=float(s.end_s)))
    return sorted(out, key=lambda c: (c["stem"], c["s"]))


def release_clips(ds):
    """3MDAD / DAD clips from the surviving release_v2 cache (the raw frames are gone):
    [dict(clip, ds, cls, label, side, s, e)]. Window = first..last cached frame, as evaluate_v2."""
    import evaluate_v2 as E

    out = []
    for clip, (cls, side, s, e, _fr, _rel) in E.load_release_clips(ds).items():
        out.append(dict(clip=clip, ds=ds, cls=cls, side=side,
                        label=clip.split("_", 1)[1] if ds == "dad" else clip.split("_")[-1],
                        s=float(s), e=float(e)))
    return out


def rows_v2(ds, split):
    p = A / "data" / "v2" / f"{ds}.csv"
    return [r for r in csv.DictReader(open(p, encoding="utf8")) if r["split"] == split]


CARRY_GRACE_S = 1.0


def onsets(events, s, e, positive):
    """events: [(start, end)] of ONE alert -> alerts counted for the clip window [s, e].
    Onsets inside [s, e] count. An alert already on at s: for a positive clip it counts once (if
    nothing else did); for a NEGATIVE clip it counts as one false alarm if it is still on more than
    CARRY_GRACE_S into the clip (so a model that never switches off is charged, while a real alert
    winding down at a clip boundary is not)."""
    n = sum(1 for a, _ in events if s <= a <= e)
    carried = [(a, z) for a, z in events if a < s <= z]
    if positive:
        if not n and carried:
            n = 1
    else:
        n += sum(1 for a, z in carried if z > s + CARRY_GRACE_S)
    return n


def score(clips, events_of, positive_cls, negative_filter=None):
    """clips: list of clip dicts; events_of(clip) -> [(start, end)] alert intervals in the clip's
    time base (None = the model has no output for this clip -> raises); positive_cls: set of
    classes that are positives; negative_filter(clip) -> bool keeps a non-positive clip in the
    table (default: every non-positive clip)."""
    tp = fn = fp = tn = fa = 0
    hours = 0.0
    fa_by = defaultdict(int)
    missed = []
    for c in clips:
        pos = c["cls"] in positive_cls
        if not pos and negative_filter is not None and not negative_filter(c):
            continue
        ev = events_of(c)
        if ev is None:
            raise KeyError(f"no output for {c['clip']}")
        n = onsets(ev, c["s"], c["e"], pos)
        hours += (c["e"] - c["s"]) / 3600
        if pos:
            tp += n > 0
            fn += n == 0
            if n == 0:
                missed.append(c["clip"])
        else:
            fp += n > 0
            tn += n == 0
            fa += n
            if n:
                fa_by[c.get("label", c["cls"])] += n
    N = tp + fn + fp + tn
    prec = tp / (tp + fp) if tp + fp else None
    rec = tp / (tp + fn) if tp + fn else None
    f1 = 2 * prec * rec / (prec + rec) if prec and rec else (0.0 if rec is not None else None)
    r = lambda x: None if x is None else round(x, 3)  # noqa: E731
    return dict(clips=N, positives=tp + fn, negatives=fp + tn, hours=round(hours, 3),
                TP=tp, FP=fp, FN=fn, TN=tn, accuracy=r((tp + tn) / N if N else None),
                precision=r(prec), recall=r(rec), F1=r(f1), false_alarms=fa,
                false_alarms_per_h=round(fa / hours, 2) if hours else None,
                false_alarms_by_label=dict(sorted(fa_by.items(), key=lambda kv: -kv[1])),
                missed=missed)


def intervals(ts, on):
    """Per-frame booleans -> [(start, end)] intervals."""
    ev, start, t = [], None, 0.0
    for t, o in zip(ts, on):
        if o and start is None:
            start = float(t)
        elif not o and start is not None:
            ev.append((start, float(t)))
            start = None
    if start is not None:
        ev.append((start, float(t)))
    return ev
