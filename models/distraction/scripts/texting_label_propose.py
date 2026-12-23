"""Propose possession labels (held / resting / look-alike / none) on Drive&Act inner-mirror NIR.

Rule (see propose_label): the shipped det_v2d detector (phone/drink/food, conf >= 0.15) plus the
Drive&Act object-level interval kind. Proposals only: AI reviewers confirm from contact sheets.

  python scripts/texting_label_propose.py [--out D:/rtdms-data/texting-ir-clean/labels-v1]
"""

import argparse
import csv
import io
import json
import random
import time
import zipfile
from pathlib import Path

import cv2
import numpy as np

ROOT = Path("D:/rtdms-data/texting-ir-clean/driveact")
OUT = Path("D:/rtdms-data/texting-ir-clean/labels-v1")
FPS = 30
MIN_SCORE = 0.15
DRIVER_X0, DRIVER_Y0, DRIVER_Y1 = 0.30, 0.05, 0.95  # driver sits in the right part of the mirror
KINDS = ("P_INT", "P_TRANS", "OBJ", "REST")
WEIGHTS = {"P_INT": 0.34, "P_TRANS": 0.16, "OBJ": 0.25, "REST": 0.25}
HAND_OBJECTS = {"food", "bottle", "magazine", "newspaper", "writing_pad", "pen", "glasses_case"}
MARGIN = 2 * FPS  # REST frames stay this far from any phone interval
COLUMNS = ["id", "subject", "video", "t", "frame", "interval_label", "interval_detail",
           "phone_box", "phone_score", "obj_box", "obj_class", "obj_score", "proposed_label",
           "crop_path", "thumb_path", "tile_path"]


def propose_label(kind, phone, obj):
    """kind: interval kind of the frame; phone/obj: top detection (box, score[, cls]) or None.

    P_TRANS (reaching/placing/retracting) -> unclear. P_INT: phone box -> held_phone, else unclear
    (detector miss or phone hidden: not trusted as no_phone). Elsewhere: phone box ->
    resting_phone, drink/food box -> lookalike_held, nothing -> no_phone."""
    if kind == "P_TRANS":
        return "unclear"
    if kind == "P_INT":
        return "held_phone" if phone else "unclear"
    if phone:
        return "resting_phone"
    return "lookalike_held" if obj else "no_phone"


def read_intervals(zf):
    """objectlevel csv -> {file_id: [(a, b, kind, detail)]} (frames at 30 fps)."""
    name = "activities_3s/inner_mirror/objectlevel.chunks_90.csv"
    rows = csv.DictReader(io.TextIOWrapper(zf.open(name), encoding="utf-8-sig"))
    out = {}
    for r in rows:
        obj, act = r["object"], r["activity"]
        if obj == "phone":
            kind = "P_INT" if act == "interacting" else "P_TRANS"
        elif obj in HAND_OBJECTS and act == "interacting":
            kind = "OBJ"
        else:
            kind = "REST"
        out.setdefault(r["file_id"], []).append(
            (int(r["frame_start"]), int(r["frame_end"]), kind, f"{act}:{obj}:{r['location']}"))
    return out


def frame_kind(f, spans):
    """Interval kind at frame f (phone beats object beats rest); None if REST is too near a phone
    interval or the frame is not annotated as a calm non-phone frame."""
    hit = [s for s in spans if s[0] <= f < s[1]]
    for kind in ("P_INT", "P_TRANS", "OBJ"):
        for s in hit:
            if s[2] == kind:
                return kind, s[3]
    near = any(s[2].startswith("P_") and s[0] - MARGIN <= f < s[1] + MARGIN for s in spans)
    return (None, "") if near else ("REST", hit[0][3] if hit else "unannotated")


def candidates(spans, n_frames):
    """1 Hz candidate seconds per kind: {kind: [(t, detail)]}."""
    out = {k: [] for k in KINDS}
    for t in range(1, n_frames // FPS - 1):
        kind, detail = frame_kind(t * FPS, spans)
        if kind:
            out[kind].append((t, detail))
    return out


def allocate(avail, quota, weights=WEIGHTS):
    """avail: {kind: n available} -> {kind: n to take}; targets by weight, spare quota goes to
    kinds that still have frames (round robin)."""
    take = {k: min(avail.get(k, 0), round(quota * w)) for k, w in weights.items()}
    while sum(take.values()) < quota:
        free = [k for k in weights if take[k] < avail.get(k, 0)]
        if not free:
            break
        for k in free:
            if sum(take.values()) < quota:
                take[k] += 1
    return take


def plan(pools, total, seed=0):
    """pools: {subject: {kind: [(video, t, detail)]}} -> [(subject, kind, video, t, detail)],
    capped at `total`, equal quota per subject."""
    rng = random.Random(seed)
    quota = total // max(1, len(pools))
    picks = []
    for subject in sorted(pools, key=lambda s: int(s) if s.isdigit() else s):
        pool = pools[subject]
        take = allocate({k: len(v) for k, v in pool.items()}, quota)
        for kind, n in take.items():
            picks += [(subject, kind, *c) for c in rng.sample(pool[kind], n)]
    return picks


def make_detector(weights):
    from rtdms_distraction.config import DetectorConfig
    from rtdms_distraction.detector import make_detector as make

    cfg = DetectorConfig(backend="onnx", weights=str(weights), imgsz=512, num_threads=2,
                         class_map={"phone": "phone", "drink": "drink", "food": "food"},
                         conf=dict.fromkeys(("phone", "drink", "food"), MIN_SCORE))
    return make(cfg)


def crop_box(box, w, h):
    """Region for the crop: box x2.5 (min 160 px) around its centre, else the fixed driver area."""
    if box is None:
        return int(DRIVER_X0 * w), int(DRIVER_Y0 * h), w, int(DRIVER_Y1 * h)
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    half = max(80, 1.25 * max(box[2] - box[0], box[3] - box[1]))
    return (int(max(0, cx - half)), int(max(0, cy - half)), int(min(w, cx + half)),
            int(min(h, cy + half)))


def fit(img, longest):
    h, w = img.shape[:2]
    s = longest / max(h, w)
    return cv2.resize(img, (round(w * s), round(h * s)), interpolation=cv2.INTER_AREA) \
        if s < 1 else img


def draw(img, boxes):
    out = cv2.cvtColor(img, cv2.COLOR_GRAY2BGR) if img.ndim == 2 else img.copy()
    for box, color in boxes:
        if box:
            cv2.rectangle(out, tuple(int(v) for v in box[:2]), tuple(int(v) for v in box[2:]),
                          color, 3)
    return out


def tile_view(gray, boxes, shift):
    """Driver-area view for the contact sheet, 300x220 max, boxes drawn."""
    w, h = gray.shape[1], gray.shape[0]
    x0, y0, y1 = int(DRIVER_X0 * w), int(DRIVER_Y0 * h), int(DRIVER_Y1 * h)
    view = draw(gray[y0:y1, x0:], [((b[0] - x0, b[1] - y0, b[2] - x0, b[3] - y0) if b else None, c)
                                   for b, c in boxes])
    s = min(300 / view.shape[1], 220 / view.shape[0])
    return cv2.resize(view, None, fx=s, fy=s, interpolation=cv2.INTER_AREA)


def process(det, cap, row, out):
    cap.set(cv2.CAP_PROP_POS_FRAMES, row["frame"])
    ok, frame = cap.read()
    if not ok:
        return None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    x0 = int(DRIVER_X0 * w)
    dets = det.detect(cv2.cvtColor(gray[:, x0:], cv2.COLOR_GRAY2BGR))
    best = {}
    for d in dets:
        if d.conf >= MIN_SCORE and (d.cls not in best or d.conf > best[d.cls].conf):
            best[d.cls] = d
    phone = best.get("phone")
    other = max((best[c] for c in ("drink", "food") if c in best), key=lambda d: d.conf,
                default=None)
    pb = (phone.box.x1 + x0, phone.box.y1, phone.box.x2 + x0, phone.box.y2) if phone else None
    ob = (other.box.x1 + x0, other.box.y1, other.box.x2 + x0, other.box.y2) if other else None
    row.update(phone_box=_fmt(pb), phone_score=f"{phone.conf:.3f}" if phone else "",
               obj_box=_fmt(ob), obj_class=other.cls if other else "",
               obj_score=f"{other.conf:.3f}" if other else "")
    row["proposed_label"] = propose_label(row["interval_label"],
                                          (pb, phone.conf) if phone else None,
                                          (ob, other.conf) if other else None)
    boxes = [(pb, (0, 0, 255)), (ob, (0, 200, 0))]
    cx0, cy0, cx1, cy1 = crop_box(pb or ob, w, h)
    crop = fit(gray[cy0:cy1, cx0:cx1], 256)
    thumb = fit(draw(gray, boxes), 320)
    for sub, img in (("crops", crop), ("thumbs", thumb), ("tiles", tile_view(gray, boxes, x0))):
        cv2.imwrite(str(out / sub / f"{row['id']}.png"), img)
        row[{"crops": "crop_path", "thumbs": "thumb_path", "tiles": "tile_path"}[sub]] = \
            f"{sub}/{row['id']}.png"
    return row


def _fmt(b):
    return " ".join(f"{v:.0f}" for v in b) if b else ""


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--total", type=int, default=800)
    ap.add_argument("--weights", type=Path, default=Path("models/det_v2d_ir_512.onnx").resolve())
    args = ap.parse_args()
    out = args.out
    for sub in ("crops", "thumbs", "tiles"):
        (out / sub).mkdir(parents=True, exist_ok=True)
    index = json.loads((ROOT / "index.json").read_text())
    with zipfile.ZipFile(ROOT / "activities.zip") as zf:
        spans = read_intervals(zf)
    pools, counts = {}, {}
    for key, info in index.items():
        path = ROOT / key
        file_id = key.removeprefix("inner_mirror/").removesuffix(".mp4")
        if not path.exists() or file_id not in spans:
            continue
        cap = cv2.VideoCapture(str(path))
        n = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        cap.release()
        for kind, items in candidates(spans[file_id], n).items():
            pools.setdefault(info["driver"], {k: [] for k in KINDS})[kind] += [
                (key, t, d) for t, d in items]
    picks = plan(pools, args.total)
    det = make_detector(args.weights)
    rows, start = [], time.perf_counter()
    det_time = 0.0
    caps = {}
    ordered = sorted(picks, key=lambda p: (p[2], p[3]))
    for i, (subject, kind, video, t, detail) in enumerate(ordered):
        if video not in caps:
            caps[video] = cv2.VideoCapture(str(ROOT / video))
        cap = caps[video]
        row = dict(id=f"{i + 1:04d}", subject=subject, video=video, t=t, frame=t * FPS,
                   interval_label=kind, interval_detail=detail)
        t0 = time.perf_counter()
        row = process(det, cap, row, out)
        det_time += time.perf_counter() - t0
        if row:
            rows.append(row)
        counts[subject] = counts.get(subject, 0) + 1
    rows.sort(key=lambda r: r["id"])
    with (out / "manifest.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, COLUMNS, extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)
    stats = {"n": len(rows), "per_label": {}, "per_subject": {}, "per_kind": {},
             "detector_ms_per_frame": 1000 * det_time / max(1, len(rows)),
             "total_s": time.perf_counter() - start}
    for r in rows:
        for key, val in (("per_label", r["proposed_label"]), ("per_subject", r["subject"]),
                         ("per_kind", r["interval_label"])):
            stats[key][val] = stats[key].get(val, 0) + 1
    (out / "stats.json").write_text(json.dumps(stats, indent=1))
    print(json.dumps(stats, indent=1))
    np.seterr()


if __name__ == "__main__":
    main()
