#!/usr/bin/env python3
"""Texting v3, step 3: alert-level evaluation on held-out drivers (the release gate).

    # run the live stack once over the val recordings and cache its per-frame inputs
    python scripts/texting_eval.py data/recordings_val --cache runs/texting/val_cache.jsonl
    # re-score the cache with other thresholds, no models needed
    python scripts/texting_eval.py --cache runs/texting/val_cache.jsonl --sweep \\
        p_phone=0.5,0.6,0.7 on_frac=0.5,0.6,0.7 look_frac=0,0.25,0.4

Per texting segment (label texting*): caught if the alert is on at any time inside it; latency
= first on - segment start. False alarm = an alert onset inside any other segment (the first
`--grace` s after a texting segment are not counted: the alert is still switching off). Reports
recall, median latency, false alarms per hour of non-texting time, false alarms by label (which
negative fools it) and recall by subject. Gate (docs/TEXTING.md): recall >= --min-recall and
FA/h <= --max-fa-h.

Only the TextingLogic thresholds (p_phone, on_frac, off_frac, look_frac, window_s, ...) can be
swept from the cache; the look-down thresholds (pitch_down_deg, gaze_*) and the crop / zone
settings change what is cached, so they need a fresh run.
"""

from __future__ import annotations

import argparse
import itertools
import json
import statistics
import sys
from collections import Counter, defaultdict
from dataclasses import replace
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

from texting_common import (  # noqa: E402
    add_view_args,
    face_center,
    find_videos,
    frames,
    is_texting,
    label_at,
    load_timeline,
    source_of,
    subject_of,
)

from rtdms_distraction.texting import TextingConfig, TextingLogic, load_texting_config  # noqa: E402


def parse_args(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    p.add_argument("inputs", nargs="*", help="labelled recordings (omit to score --cache only)")
    p.add_argument("--cache", help="JSONL of per-frame logic inputs (written when inputs given)")
    p.add_argument("--sweep", nargs="*", help="key=v1,v2,... TextingLogic thresholds to grid")
    p.add_argument("--grace", type=float, default=1.5)
    p.add_argument("--min-recall", type=float, default=0.85)
    p.add_argument("--max-fa-h", type=float, default=2.0)
    p.add_argument("--only-subjects", help="comma-separated: score only these subjects' videos")
    p.add_argument("--stride", type=int, default=1,
                   help="run on every Nth frame (3 = 10 fps from 30, like the Pi)")
    add_view_args(p)
    return p.parse_args(argv)


def run_models(videos, args, cfg: TextingConfig) -> list[dict]:
    """Live stack per video -> {video, subject, timeline, obs: [(t, look, phone_p, ran)]}."""
    from rtdms_distraction.config import load_pipeline_config
    from rtdms_distraction.texting import (
        PhoneInHand,
        PoseSampler,
        TextingDetector,
        ncnn_pose_estimator,
    )

    pcfg = load_pipeline_config(args.config, args.profile)
    clf = PhoneInHand(cfg.model, 4)
    est = ncnn_pose_estimator(pcfg.pose.weights, pcfg.pose.imgsz, 4)
    out = []
    for i, video in enumerate(videos):
        det = TextingDetector(cfg, clf)
        sampler = PoseSampler(est, cfg.pose_dt)
        obs = []
        tl = load_timeline(video)

        def labelled(t, tl=tl):  # only labelled time is scored: skip the rest undecoded
            return label_at(tl, t, 0.0) is not None

        for t, gray, face in frames(video, args, keep=labelled):
            kp, ran = sampler.sample(t, gray, face_center(face))
            det.feed(t, gray, face, kp, ran)
            look, p, ran = det.last_obs
            obs.append((round(t, 3), look, None if p is None else round(p, 4), ran))
        out.append({"video": video.name, "subject": subject_of(video),
                    "source": source_of(video),
                    "timeline": load_timeline(video), "obs": obs})
        print(f"[{i + 1}/{len(videos)}] {video.name}: {len(obs)} frames", flush=True)
    return out


def replay(rec: dict, cfg: TextingConfig) -> list[tuple[float, bool]]:
    lg = TextingLogic(cfg)
    return [(t, lg.update(t, look, p, ran)["texting"] is True) for t, look, p, ran in rec["obs"]]


def score(recs: list[dict], cfg: TextingConfig, grace: float) -> dict:
    caught, total, lat = 0, 0, []
    fa, fa_by, neg_s = 0, Counter(), 0.0
    by_subj: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    for rec in recs:
        states = replay(rec, cfg)
        tl = rec["timeline"]
        for a, b, lab in tl:
            if is_texting(lab):
                total += 1
                by_subj[rec["subject"]][1] += 1
                on = [t for t, s in states if a <= t < b and s]
                if on:
                    caught += 1
                    by_subj[rec["subject"]][0] += 1
                    lat.append(on[0] - a)
            else:
                neg_s += b - a
        prev = False
        for t, s in states:
            if s and not prev:
                seg = next(((a, b, lab) for a, b, lab in tl if a <= t < b), None)
                after_texting = any(is_texting(lab) and b <= t < b + grace for a, b, lab in tl)
                if seg is not None and not is_texting(seg[2]) and not after_texting:
                    fa += 1
                    fa_by[seg[2]] += 1
            prev = s
    return {"recall": caught / total if total else None, "caught": caught, "total": total,
            "latency_med": statistics.median(lat) if lat else None, "fa": fa,
            "fa_h": fa / (neg_s / 3600) if neg_s else None, "neg_h": neg_s / 3600,
            "fa_by": dict(fa_by.most_common()),
            "by_subject": {k: f"{v[0]}/{v[1]}" for k, v in sorted(by_subj.items())}}


def passes(r: dict, args) -> bool:
    return (r["recall"] is not None and r["recall"] >= args.min_recall
            and r["fa_h"] is not None and r["fa_h"] <= args.max_fa_h)


def report(r: dict, args) -> bool:
    rec = "-" if r["recall"] is None else f"{r['recall']:.1%}"
    lat = "-" if r["latency_med"] is None else f"{r['latency_med']:.2f} s"
    fah = "-" if r["fa_h"] is None else f"{r['fa_h']:.1f}"
    print(f"recall {rec} ({r['caught']}/{r['total']} texting segments), median latency {lat}")
    print(f"false alarms {r['fa']} in {r['neg_h']:.2f} h of non-texting = {fah} / h")
    print("false alarms by label:", r["fa_by"] or "none")
    print("recall by subject:", r["by_subject"])
    ok = passes(r, args)
    print(f"GATE (recall >= {args.min_recall:.0%}, FA/h <= {args.max_fa_h}):",
          "PASS" if ok else "FAIL")
    return ok


def main(argv=None) -> int:
    args = parse_args(argv)
    cfg = load_texting_config(args.texting_config)
    if args.model:
        cfg = replace(cfg, model=args.model)
    if args.inputs:
        videos = find_videos(args.inputs)
        if args.only_subjects:
            only = {s.strip() for s in args.only_subjects.split(",")}
            videos = [v for v in videos if subject_of(v) in only]
        if not videos:
            print("no labelled videos found")
            return 1
        recs = run_models(videos, args, cfg)
        if args.cache:
            Path(args.cache).parent.mkdir(parents=True, exist_ok=True)
            with open(args.cache, "w", encoding="utf8") as f:
                for r in recs:
                    f.write(json.dumps(r) + "\n")
    elif args.cache:
        recs = [json.loads(line) for line in open(args.cache, encoding="utf8")]
    else:
        print("give recordings and / or --cache")
        return 2

    if not args.sweep:
        sources = sorted({r.get("source", "own") for r in recs})
        if len(sources) > 1:  # each source on its own first; the gate is on all of them
            for src in sources:
                print(f"--- {src}")
                report(score([r for r in recs if r.get("source", "own") == src], cfg,
                             args.grace), args)
            print("--- all")
        return 0 if report(score(recs, cfg, args.grace), args) else 1
    grid = {}
    for item in args.sweep:
        k, vs = item.split("=")
        if not hasattr(cfg, k):
            raise SystemExit(f"unknown key {k}")
        grid[k] = [float(v) for v in vs.split(",")]
    rows = []
    for combo in itertools.product(*grid.values()):
        c = replace(cfg, **dict(zip(grid, combo, strict=True)))
        r = score(recs, c, args.grace)
        rows.append((combo, r))
    # best first: gate passers, then by recall, then fewest false alarms
    rows.sort(key=lambda x: (-passes(x[1], args), -(x[1]["recall"] or 0), x[1]["fa_h"] or 0))
    print("  ".join(grid) + "  | recall  FA/h  latency")
    for combo, r in rows:
        lat = "-" if r["latency_med"] is None else f"{r['latency_med']:.2f}"
        rec = "-" if r["recall"] is None else f"{r['recall']:.1%}"
        fah = "-" if r["fa_h"] is None else f"{r['fa_h']:.1f}"
        mark = "  PASS" if passes(r, args) else ""
        print("  ".join(f"{v:g}" for v in combo) + f"  | {rec}  {fah}  {lat}{mark}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
