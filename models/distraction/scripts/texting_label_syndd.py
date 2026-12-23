"""Propose possession labels on SynDD rear-view NIR TRAIN drivers (same pipeline as Drive&Act).

Reuses texting_label_propose (detector, label rule, writers) and texting_label_sheets (sheets).
Only SynDD records('train') are read; val/test videos are never opened (test is locked).

  python scripts/texting_label_syndd.py [--out D:/rtdms-data/texting-ir-clean/labels-v2-syndd]
"""

import argparse
import csv
import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np
import texting_label_propose as prop
import texting_label_sheets as sheets
from texting_wide_data import BASE, SOURCE, records

OUT = BASE / "labels-v2-syndd"
CALL, TEXT = {2, 3}, {5, 6}  # phone_right/left_ear, phone_in_hand
HAND_OBJECTS = {1, 4, 7, 9, 10}  # drinking, eating, reaching, pickup
KINDS = ("P_INT", "OBJ", "REST")
WEIGHTS = {"P_INT": 0.35, "OBJ": 0.30, "REST": 0.35}
CROP_X0, CROP_W, CROP_H = 512, 1408, 1056  # driver side of the rear view, as texting_wide_data
MARGIN, EDGE = 2, 0.5  # REST seconds stay this far from phone events; inside-event edge trim
MIN_ZONE_DRIVERS, MIN_ZONE_SHARE = 3, 0.05
COLUMNS = prop.COLUMNS + ["false_zone"]


def check_split():
    """Return train drivers; assert no overlap with val/test using manifest metadata only."""
    data = json.loads((BASE / "syndd/manifest.json").read_text())["videos"].values()
    by = {}
    for v in data:
        if v["split"] != "quarantine":
            by.setdefault(v["split"], set()).add(v["driver"])
    train = {v["driver"] for v in records("train")}
    assert train == by["train"], "train drivers differ from manifest"
    held = by.get("val", set()) | by.get("test", set())
    assert not (train & held), f"driver overlap: {train & held}"
    return sorted(train)


def kind_at(events, t):
    """(kind, detail) of second t from [start, end, label] events; None if REST is near a phone."""
    hit = [e for e in events if e[0] + EDGE <= t < e[1] - EDGE]
    for kind, ids in (("P_INT", CALL | TEXT), ("OBJ", HAND_OBJECTS)):
        for *_, c in hit:
            if c in ids:
                return kind, f"class{c}"
    if any(c in CALL | TEXT and a - MARGIN <= t < b + MARGIN for a, b, c in events):
        return None, ""
    inside = [e for e in events if e[0] <= t < e[1]]
    return "REST", f"class{inside[0][2]}" if inside else "unannotated"


def candidates(events, duration):
    out = {k: [] for k in KINDS}
    for t in range(1, int(duration) - 1):
        kind, detail = kind_at(events, t)
        if kind:
            out[kind].append((t, detail))
    return out


def plan(pools, total, weights=WEIGHTS, seed=0):
    """pools {driver: {kind: [(video, t, detail)]}} -> [(driver, kind, video, t, detail)];
    equal quota per driver (<= total overall), by weight, spare quota to kinds with frames."""
    rng = random.Random(seed)
    quota = total // max(1, len(pools))
    picks = []
    for driver in sorted(pools):
        pool = pools[driver]
        take = prop.allocate({k: len(pool.get(k, [])) for k in weights}, quota, weights)
        for kind, n in take.items():
            picks += [(driver, kind, *c) for c in rng.sample(pool[kind], n)]
    return picks


def box_iou(a, b):
    w = min(a[2], b[2]) - max(a[0], b[0])
    h = min(a[3], b[3]) - max(a[1], b[1])
    inter = max(0, w) * max(0, h)
    union = (a[2] - a[0]) * (a[3] - a[1]) + (b[2] - b[0]) * (b[3] - b[1]) - inter
    return inter / union if union > 0 else 0.0


def find_false_zone(hits, n_frames, iou=0.3):
    """hits: [(driver, box)] phone boxes on no-phone (normal driving) frames, crop coords.
    Largest IoU cluster present in >= MIN_ZONE_DRIVERS drivers and >= MIN_ZONE_SHARE of frames."""
    best = None
    for _, b in hits:
        members = [(d, m) for d, m in hits if box_iou(b, m) >= iou]
        drivers = {d for d, _ in members}
        if len(drivers) >= MIN_ZONE_DRIVERS and len(members) >= MIN_ZONE_SHARE * n_frames \
                and (best is None or len(members) > len(best)):
            best = members
    if not best:
        return None
    return [float(np.median([m[i] for _, m in best])) for i in range(4)] + [len(best)]


def in_zone(box, zone):
    """True if the box centre lies inside the false zone (or IoU >= 0.3 with it)."""
    if not box or not zone:
        return False
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return (zone[0] <= cx <= zone[2] and zone[1] <= cy <= zone[3]) or box_iou(box, zone[:4]) >= 0.3


class CropCap:
    """cv2.VideoCapture wrapper returning the driver-side crop (timestamp strip masked)."""

    def __init__(self, path):
        self.cap = cv2.VideoCapture(str(path))
        self.fps = self.cap.get(cv2.CAP_PROP_FPS) or 30.0

    def duration(self):
        return self.cap.get(cv2.CAP_PROP_FRAME_COUNT) / self.fps

    def set(self, prop_id, value):
        return self.cap.set(prop_id, value)

    def read(self):
        ok, frame = self.cap.read()
        if not ok:
            return False, None
        frame = frame[:CROP_H, CROP_X0:CROP_X0 + CROP_W].copy()
        frame[973:, 550:1320] = 112  # date/time overlay
        return True, frame


def detect_phone(det, cap, t):
    """Top phone box (crop coords) at second t, or None; (None, False) if the read failed."""
    cap.set(cv2.CAP_PROP_POS_FRAMES, round(t * cap.fps))
    ok, frame = cap.read()
    if not ok:
        return None, False
    best = None
    for d in det.detect(frame):
        if d.cls == "phone" and d.conf >= prop.MIN_SCORE and (best is None or d.conf > best.conf):
            best = d
    return ((best.box.x1, best.box.y1, best.box.x2, best.box.y2) if best else None), True


def pick_rest(stage1, zone, per_driver, rng, share=0.6):
    """Oversample REST frames with a phone box outside the false zone (up to `share` of quota)."""
    out = []
    for driver in sorted(per_driver):
        rows = [r for r in stage1 if r["driver"] == driver]
        hot = [r for r in rows if r["box"] and not in_zone(r["box"], zone)]
        rest = [r for r in rows if r not in hot]
        rng.shuffle(hot)
        rng.shuffle(rest)
        n_hot = min(len(hot), round(per_driver[driver] * share))
        chosen = hot[:n_hot] + rest[: per_driver[driver] - n_hot]
        chosen += hot[n_hot:][: per_driver[driver] - len(chosen)]
        out += chosen
    return out


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--total", type=int, default=800)
    ap.add_argument("--weights", type=Path, default=Path("models/det_v2d_ir_512.onnx").resolve())
    args = ap.parse_args()
    out, start = args.out, time.perf_counter()
    for sub in ("crops", "thumbs", "tiles"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    drivers = check_split()
    prop.DRIVER_X0 = 0.0  # frames are already the driver-side crop
    caps, pools = {}, {}
    for v in records("train"):
        caps[v["file"]] = CropCap(SOURCE / v["file"])
        dur = caps[v["file"]].duration()
        pool = pools.setdefault(v["driver"], {k: [] for k in KINDS})
        for kind, items in candidates(v["events"], dur).items():
            pool[kind] += [(v["file"], t, d) for t, d in items]
    quota = args.total // len(pools)
    rest_q = round(quota * WEIGHTS["REST"])
    det = prop.make_detector(args.weights)
    rng = random.Random(1)

    # stage 1: detect on 2x REST candidates (false zone + oversampling of phone-seen frames)
    s1 = plan({d: {"REST": p["REST"]} for d, p in pools.items()}, 2 * rest_q * len(pools),
              {"REST": 1.0}, seed=2)
    stage1 = []
    for driver, _, video, t, detail in sorted(s1, key=lambda p: (p[2], p[3])):
        box, ok = detect_phone(det, caps[video], t)
        if ok:
            stage1.append(dict(driver=driver, video=video, t=t, detail=detail, box=box))
    normal = [r for r in stage1 if r["detail"] == "class0"]
    zone = find_false_zone([(r["driver"], r["box"]) for r in normal if r["box"]], len(normal))
    rest = pick_rest(stage1, zone, dict.fromkeys(pools, rest_q), rng)

    # stage 2: full proposals
    picks = [p for p in plan(pools, args.total, seed=3)
             if p[1] != "REST"]
    picks = [(p[0], p[1], p[2], p[3], p[4]) for p in picks]
    picks += [(r["driver"], "REST", r["video"], r["t"], r["detail"]) for r in rest]
    rows, det_time = [], 0.0
    for i, (driver, kind, video, t, detail) in enumerate(sorted(picks, key=lambda p: (p[2], p[3]))):
        cap = caps[video]
        row = dict(id=f"{i + 1:04d}", subject=driver, video=video, t=t,
                   frame=round(t * cap.fps), interval_label=kind, interval_detail=detail)
        t0 = time.perf_counter()
        row = prop.process(det, cap, row, out)
        det_time += time.perf_counter() - t0
        if row:
            box = [float(x) for x in row["phone_box"].split()] if row["phone_box"] else None
            row["false_zone"] = int(in_zone(box, zone))
            rows.append(row)
    rows.sort(key=lambda r: r["id"])
    with (out / "manifest.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)
    stats = {"n": len(rows), "n_drivers": len(drivers), "drivers": drivers,
             "false_zone_box_xyxy_crop_px": zone[:4] if zone else None,
             "false_zone_hits": zone[4] if zone else 0, "false_zone_frames_checked": len(normal),
             "crop": [CROP_X0, 0, CROP_W, CROP_H], "per_label": {}, "per_kind": {},
             "per_subject": {}, "flagged_false_zone": sum(r["false_zone"] for r in rows),
             "detector_ms_per_frame": 1000 * det_time / max(1, len(rows))}
    for r in rows:
        for key, val in (("per_label", r["proposed_label"]), ("per_kind", r["interval_label"]),
                         ("per_subject", r["subject"])):
            stats[key][val] = stats[key].get(val, 0) + 1
    stats["total_s"] = time.perf_counter() - start
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps({k: v for k, v in stats.items() if k != "drivers"}, indent=1))
    sys.argv = ["texting_label_sheets", "--out", str(out)]
    sheets.main()


if __name__ == "__main__":
    main()
