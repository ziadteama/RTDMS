"""Blind evaluation labels on SynDD VAL drivers: fixed-time frames, no detector, no boxes.

Only SynDD records('val') are opened (test is locked). Frames are chosen at evenly spaced
times per interval kind, so the detector trained on train drivers cannot bias the sample.

  python scripts/texting_label_syndd_val.py [--out D:/rtdms-data/.../labels-v3-syndd-val]
"""

import argparse
import csv
import json
import random
import time
from pathlib import Path

import cv2
import texting_label_sheets as sheets
from texting_label_propose import fit
from texting_label_syndd import KINDS, CropCap, candidates
from texting_wide_data import BASE, SOURCE, records

OUT = BASE / "labels-v3-syndd-val"
WEIGHTS = {"P_INT": 0.40, "OBJ": 0.30, "REST": 0.30}
COLUMNS = ["id", "subject", "video", "t", "frame", "interval_label", "interval_detail",
           "proposed_label", "crop_path", "tile_path"]


def check_split():
    """Return val drivers; assert none is a train driver (manifest metadata only)."""
    val = {v["driver"] for v in records("val")}
    train = {v["driver"] for v in records("train")}
    assert val and not (val & train), f"driver overlap: {val & train}"
    return sorted(val)


def spread(items, n):
    """n items evenly spaced through a time-ordered list (all of it if n >= len)."""
    if n >= len(items):
        return list(items)
    return [items[(2 * i + 1) * len(items) // (2 * n)] for i in range(n)]


def quotas(total, weights=WEIGHTS):
    """Integer per-kind quota summing to total, by weight."""
    q = {k: int(total * w) for k, w in weights.items()}
    q["REST"] += total - sum(q.values())
    return q


def plan(pools, per_driver):
    """pools {driver: {kind: [(video, t, detail)]}} -> [(driver, kind, video, t, detail)];
    a kind with too few frames passes its spare quota to REST, then the other kinds."""
    out = []
    for driver in sorted(pools):
        pool, q = pools[driver], quotas(per_driver)
        spare = 0
        for k in KINDS:
            spare += max(0, q[k] - len(pool[k]))
        for k in ("REST", "OBJ", "P_INT"):
            extra = min(spare, max(0, len(pool[k]) - q[k]))
            q[k] += extra
            spare -= extra
        for k in KINDS:
            out += [(driver, k, *c) for c in spread(sorted(pool[k]), q[k])]
    return out


def sheet_order(ids, seed=0):
    ids = list(ids)
    random.Random(seed).shuffle(ids)
    return sheets.chunks(ids)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--per-driver", type=int, default=60)
    args = ap.parse_args()
    out, start = args.out, time.perf_counter()
    for sub in ("crops", "tiles", "sheets"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    drivers = check_split()
    caps, pools = {}, {}
    for v in records("val"):
        caps[v["file"]] = CropCap(SOURCE / v["file"])
        pool = pools.setdefault(v["driver"], {k: [] for k in KINDS})
        for kind, items in candidates(v["events"], caps[v["file"]].duration()).items():
            pool[kind] += [(v["file"], t, d) for t, d in items]
    picks = sorted(plan(pools, args.per_driver), key=lambda p: (p[2], p[3]))
    rows = []
    for driver, kind, video, t, detail in picks:
        cap = caps[video]
        cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * cap.fps))
        ok, frame = cap.read()
        if not ok:
            continue
        rid = f"{len(rows) + 1:04d}"
        gray = cv2.cvtColor(cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
        cv2.imwrite(str(out / "crops" / f"{rid}.png"), fit(gray, 512))
        s = min(300 / gray.shape[1], 220 / gray.shape[0])
        cv2.imwrite(str(out / "tiles" / f"{rid}.png"),
                    cv2.resize(gray, None, fx=s, fy=s, interpolation=cv2.INTER_AREA))
        rows.append(dict(id=rid, subject=driver, video=video, t=t, frame=round(t * cap.fps),
                         interval_label=kind, interval_detail=detail, proposed_label="unlabeled",
                         crop_path=f"crops/{rid}.png", tile_path=f"tiles/{rid}.png"))
    with (out / "manifest.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, COLUMNS)
        wr.writeheader()
        wr.writerows(rows)
    index = []
    for n, group in enumerate(sheet_order(r["id"] for r in rows), 1):
        name = f"sheets/sheet-{n:02d}.png"
        tiles = [(i, cv2.imread(str(out / "tiles" / f"{i}.png"))) for i in group]
        cv2.imwrite(str(out / name), sheets.make_sheet(tiles))
        index.append({"sheet": name, "ids": " ".join(group)})
    with (out / "sheets" / "index.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, ["sheet", "ids"])
        wr.writeheader()
        wr.writerows(index)
    stats = {"n": len(rows), "drivers": drivers, "sheets": len(index),
             "total_s": time.perf_counter() - start}
    for key in ("interval_label", "subject"):
        stats[key] = {}
        for r in rows:
            stats[key][r[key]] = stats[key].get(r[key], 0) + 1
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))


if __name__ == "__main__":
    main()

