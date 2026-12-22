"""Hand-at-mouth moments of every development video, with labels, from the saved signals.

    python episodes.py          -> feat/windows.npz + probe 1 (does the trigger see the bites?)

The sealed final drivers are read only with --which final (used once, at the end).
"""

from __future__ import annotations

import argparse
import csv
import glob
import json
import os
import re
import sys
from multiprocessing import Pool
from pathlib import Path

import numpy as np

DIST = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(DIST / "src"), str(DIST / "action_v1" / "src")]
ROOT = Path(os.environ.get("EATING_DATA", "D:/rtdms-data/eating-2026-12"))
SYNDD = Path("D:/rtdms-data/public/syndd/A1")
DNA = Path("D:/rtdms-data/texting-ir-clean/driveact/index.json")
SPLITS = json.loads((ROOT / "splits.json").read_text())
SYNDD_NAMES = ("normal", "drinking", "call_right", "call_left", "eating", "text_right",
               "text_left", "reaching_behind", "control_panel", "pick_up_driver",
               "pick_up_passenger", "talk_right", "talk_back", "yawning", "hand_on_head",
               "singing")
DNA_IGNORE = {"preparing_food", "entering_car", "exiting_car", "opening_door_outside",
              "closing_door_outside", "standing_by_the_door", "moving_towards_door"}
FPS = 10


def _sec(text: str) -> int:
    total = 0
    for part in text.strip().split(":"):
        total = total * 60 + int(part)
    return total


def labels(name: str) -> dict:
    """{"eat": [(a, b)], "ignore": [(a, b)], "other": [(a, b, label)]} in seconds."""
    kind, user, clip = name.split("_")
    out: dict = {"eat": [], "ignore": [], "other": []}
    if kind == "syndd":
        now = None  # a few rows leave the file name blank: same clip as the row above
        for r in csv.DictReader(open(SYNDD / f"user_id_{user}" / f"user_id_{user}.csv")):
            now = (re.findall(r"\d+", r["Filename"]) or [now])[-1]
            num = re.search(r"\d+", r["Label (Primary)"] or "")
            if not num or "rear" not in (r["Camera View"] or "").lower():
                continue
            if now != clip:
                continue
            a, b = _sec(r["Start Time"]), _sec(r["End Time"])
            cls = SYNDD_NAMES[int(num[0])]
            if cls == "eating":
                out["eat"].append((a, b))
            else:
                out["other"].append((a, b, cls))
        return out
    index = json.loads(DNA.read_text())
    key = next(k for k in index if f"/vp{user}/{clip}_" in k)
    for e in index[key]["events"].values():
        a, b = e["spans"][0][0] / 30, e["spans"][-1][1] / 30
        if e["activity"] == "eating":
            out["eat"].append((a, b))
        elif e["activity"] in DNA_IGNORE:
            out["ignore"].append((a, b))
        else:
            out["other"].append((a, b, e["activity"]))
    return out


def signals(name: str):
    """Yield (t, mouth, face height, mesh or None, keypoints or None), chosen as the Pi does."""
    from held_runtime import pose_mouth

    from rtdms_distraction.pose import driver_person, Person
    from rtdms_distraction.types import Box

    fit = json.loads((DIST / "models/held_v1/mouth_fit.json").read_text())
    people = np.load(ROOT / "feat" / f"{name}.pose.npz")["people"]
    mesh = np.load(ROOT / "feat" / f"{name}.mesh.npz")["lm"].astype(np.float32)
    last = None
    for i in range(min(len(people), len(mesh))):
        t = i / FPS
        lm = mesh[i] if np.isfinite(mesh[i, 0, 0]) else None
        found = [Person(Box(*map(float, p[:4])), float(p[4]), p[5:].reshape(17, 3))
                 for p in people[i] if np.isfinite(p[4])]
        who = driver_person(found, None if lm is None else (lm[10] + lm[152]) / 2)
        kp = who.kpts if who is not None else None
        if lm is not None:
            last = (t, (lm[13] + lm[14]) / 2, float(np.linalg.norm(lm[10] - lm[152])))
        got = None
        if last is not None and t - last[0] <= 1:
            got = last[1:]
        elif kp is not None:
            got = pose_mouth(kp, fit)
        mouth, fh = got if got is not None else (None, None)
        yield t, mouth, fh, lm, kp


def build(name: str, every: int = 1) -> dict:
    from rtdms_distraction.eating import BiteTracker

    lab = labels(name)
    track = BiteTracker()
    times, xs, geo, near, dist, mesh_ok = [], [], [], [], [], []
    for i, (t, mouth, fh, lm, kp) in enumerate(signals(name)):
        if i % every:
            continue
        spot = None if mouth is None else (i, float(mouth[0]), float(mouth[1]), float(fh))
        due = track.step(t, mouth, fh, lm, kp, spot)
        near.append(track.near)
        mesh_ok.append(lm is not None)
        dist.append(track.rows[-1][1][2] if track.rows[-1][1][5] else np.nan)
        if due:
            x, spots = track.window()
            times.append(t)
            xs.append(x)
            geo.append([s if s is not None else (-1, 0, 0, 0) for s in spots])
    return {"name": name, "labels": lab, "duration": len(near) * every / FPS, "t": np.array(times),
            "x": np.array(xs, np.float32), "geo": np.array(geo, np.float32),
            "near": np.array(near), "dist": np.array(dist), "mesh_ok": np.array(mesh_ok)}


def names(which: str = "dev") -> list[str]:
    """which: dev, final (sealed: used once, at the end) or regression (old test drivers)."""
    who = [f"{kind}_{u}" for kind in ("syndd", "dna") for u in SPLITS.get(f"{kind}_{which}", [])]
    found = [Path(p).name[:-9] for p in glob.glob(str(ROOT / "feat" / "*.pose.npz"))]
    return sorted(n for n in found if n.rsplit("_", 1)[0] in who and "test" not in n)


def probe1(videos: list[dict]) -> None:
    for kind in ("syndd", "dna"):
        part = [v for v in videos if v["name"].startswith(kind)]
        spans = hit = verdicts = near_out = 0
        hours = sum(v["duration"] for v in part) / 3600
        for v in part:
            inside = np.zeros(len(v["near"]), bool)
            for a, b in v["labels"]["eat"]:
                spans += 1
                hit += any(a - 1 <= t <= b + 3 for t in v["t"])
                inside[int(a * FPS):int(b * FPS) + 1] = True
            verdicts += sum(not any(a - 1 <= t <= b + 3 for a, b in v["labels"]["eat"])
                            for t in v["t"])
            near_out += int((v["near"] & ~inside).sum())
        mesh = np.concatenate([v["mesh_ok"] for v in part]).mean() if part else 0
        print(f"{kind}: videos {len(part)}, {hours:.1f} h, mesh seen {mesh:.2f}, eating spans "
              f"{spans}, with a hand-at-mouth moment {hit} ({hit / max(1, spans):.2f}), other "
              f"verdicts per hour {verdicts / max(hours, 1e-9):.0f}")


if __name__ == "__main__":
    ap = argparse.ArgumentParser()
    ap.add_argument("--which", choices=("dev", "final", "regression"), default="dev")
    ap.add_argument("--every", type=int, default=1, help="use every n-th of 10 frames/s")
    ap.add_argument("--stem", default="windows")
    ap.add_argument("--workers", type=int, default=14)
    args = ap.parse_args()
    with Pool(args.workers) as pool:
        vids = pool.starmap(build, [(n, args.every) for n in names(args.which)], chunksize=1)
    np.savez_compressed(ROOT / "feat" / args.stem,
                        videos=np.array(json.dumps([{k: v[k] for k in ("name", "labels",
                                                                       "duration")}
                                                    for v in vids])),
                        **{f"{k}_{i}": v[k] for i, v in enumerate(vids)
                           for k in ("t", "x", "geo")})
    if args.every == 1:
        probe1(vids)
