"""Compare detector variants (det_v2d ONNX / INT8, det_v2h_fish) on held-phone vs not, offline.

Positive = held_phone; negative = no_phone + lookalike_held + resting_phone; unclear dropped.
Score per frame = max phone score >= 0.05. Datasets: Drive&Act (driver region x >= 30 %, scored
with and without the console false zone) and SynDD val blind (saved 512 px gray crops, val
drivers only; the test split is never opened).

  python scripts/texting_det_variants.py [--out D:/rtdms-data/texting-ir-clean/det-variants-v1]
"""

import argparse
import csv
import json
import time
from pathlib import Path

import cv2
import numpy as np
from texting_label_eval import evaluate, in_zone, recall_at
from texting_label_propose import DRIVER_X0, FPS, ROOT

BASE = Path("D:/rtdms-data/texting-ir-clean")
OUT = BASE / "det-variants-v1"
NEG = {"no_phone", "lookalike_held", "resting_phone"}
MIN_SCORE = 0.05
# name -> (weights relative to models/, backend, documented phone threshold)
VARIANTS = {
    "v2d_onnx": ("det_v2d_ir_512.onnx", "onnx", 0.40),
    "v2d_int8_ncnn": ("det_v2d_ir_512_det_aciq_mixed_ncnn_model", "ncnn", 0.40),
    "v2d_pt": ("det_v2d_ir_512.pt", "ultralytics", 0.40),
    "v2h_fish_ncnn": ("det_v2h_fish_512_ncnn_model", "ncnn", 0.35),
    "v2h_fish_pt": ("det_v2h_fish_512.pt", "ultralytics", 0.35),
}
FIELDS = ["dataset", "id", "subject", "label", "variant", "score", "score_noconsole"]


def make_variant(weights, backend):
    from rtdms_distraction.config import DetectorConfig
    from rtdms_distraction.detector import make_detector

    cfg = DetectorConfig(backend=backend, weights=str(Path("models") / weights), imgsz=512,
                         num_threads=2, class_map={"phone": "phone"}, conf={"phone": MIN_SCORE})
    return make_detector(cfg)


def phone_dets(det, bgr, x0=0):
    """[(box in full-frame px, score)] for phone detections >= MIN_SCORE."""
    return [((d.box.x1 + x0, d.box.y1, d.box.x2 + x0, d.box.y2), float(d.conf))
            for d in det.detect(bgr) if d.cls == "phone" and d.conf >= MIN_SCORE]


def frame_scores(dets, zone):
    """(max score, max score outside the console zone); 0 when nothing is detected."""
    return (max((s for _, s in dets), default=0.0),
            max((s for b, s in dets if not in_zone(b, zone)), default=0.0))


def read_labels(path):
    with Path(path).open(newline="") as f:
        return [r for r in csv.DictReader(f) if r["label"] == "held_phone" or r["label"] in NEG]


def driveact_frames(rows):
    """Yield (row, BGR driver region, x0) in video order, one decode per frame."""
    caps = {}
    for r in sorted(rows, key=lambda r: (r["video"], int(r["t"]))):
        cap = caps.setdefault(r["video"], cv2.VideoCapture(str(ROOT / r["video"])))
        cap.set(cv2.CAP_PROP_POS_FRAMES, int(r["t"]) * FPS)
        ok, frame = cap.read()
        if not ok:
            continue
        gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
        x0 = int(DRIVER_X0 * gray.shape[1])
        yield r, cv2.cvtColor(gray[:, x0:], cv2.COLOR_GRAY2BGR), x0


def syndd_frames(rows, folder):
    for r in rows:
        img = cv2.imread(str(folder / "crops" / f"{r['id']}.png"))
        if img is not None:
            yield r, img, 0


def run(dataset, frames, dets, zone, out_rows, timing):
    n = 0
    for r, img, x0 in frames:
        n += 1
        for name, det in dets.items():
            t0 = time.perf_counter()
            found = phone_dets(det, img, x0)
            timing.setdefault((name, dataset), []).append(time.perf_counter() - t0)
            s, sn = frame_scores(found, zone)
            out_rows.append(dict(dataset=dataset, id=r["id"], subject=r["subject"],
                                 label=r["label"], variant=name, score=s, score_noconsole=sn))
    return n


def summarise(rows, variant, dataset, score, thr):
    sub = [dict(r, s=float(r[score])) for r in rows
           if r["variant"] == variant and r["dataset"] == dataset]
    res = evaluate([dict(r, v=r["s"]) for r in sub], "s", NEG)
    pos = [r["s"] for r in sub if r["label"] == "held_phone"]
    neg = [r["s"] for r in sub if r["label"] != "held_phone"]
    res["at_threshold"] = {"thr": thr, "recall": recall_at(pos, thr),
                           "fpr": float((np.array(neg) >= thr).mean())}
    res.pop("per_subject")
    res.pop("at_default")
    return res


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=OUT)
    ap.add_argument("--limit", type=int, default=0, help="rows per dataset (smoke runs)")
    ap.add_argument("--reps", type=int, default=1000)
    args = ap.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    dets, skipped = {}, {}
    for n, (w, b, _) in VARIANTS.items():
        try:
            dets[n] = make_variant(w, b)
        except (ImportError, OSError) as e:  # e.g. ncnn DLL blocked by App Control
            skipped[n] = str(e)[:120]
    print("skipped:", skipped)
    zone = json.loads((BASE / "labels-v1/eval/summary.json").read_text())["console_zone_xyxy"]
    zone = tuple(zone)
    da = read_labels(BASE / "labels-v1/labels.csv")
    sd = read_labels(BASE / "labels-v3-syndd-val/labels.csv")
    if args.limit:
        da, sd = da[:args.limit], sd[:args.limit]
    for det in dets.values():  # warm-up
        det.detect(np.full((512, 512, 3), 114, np.uint8))
    rows, timing = [], {}
    run("driveact", driveact_frames(da), dets, zone, rows, timing)
    run("syndd_val", syndd_frames(sd, BASE / "labels-v3-syndd-val"), dets, None, rows, timing)
    with (args.out / "scores.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, FIELDS)
        wr.writeheader()
        wr.writerows(rows)
    summary = {"console_zone_xyxy": zone, "min_score": MIN_SCORE, "skipped": skipped,
               "results": {}, "ms_per_frame": {}}
    for name, (_, _, thr) in VARIANTS.items():
        if name not in dets:
            continue
        for ds, score in (("driveact", "score"), ("driveact", "score_noconsole"),
                          ("syndd_val", "score")):
            key = f"{name}/{ds}" + ("/no_console" if score == "score_noconsole" else "")
            if any(r["variant"] == name and r["dataset"] == ds for r in rows):
                summary["results"][key] = summarise(rows, name, ds, score, thr)
        for ds in ("driveact", "syndd_val"):
            t = timing.get((name, ds), [])
            if t:
                summary["ms_per_frame"][f"{name}/{ds}"] = 1000 * float(np.mean(t))
    (args.out / "summary.json").write_text(json.dumps(summary, indent=1))
    for k, v in summary["results"].items():
        print(k, f"auc={v['auc']:.3f}", v["auc_ci95"], f"r10={v['recall@10%fpr']:.3f}",
              v["at_threshold"])
    print(summary["ms_per_frame"])


if __name__ == "__main__":
    main()
