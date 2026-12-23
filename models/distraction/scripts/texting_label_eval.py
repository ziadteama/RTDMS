"""Offline separation of held_phone from lookalike_held / no_phone with the CURRENT models.

Scores per frame: det_all / det_noconsole (max phone score at >= 0.05, without boxes centred in the
centre-console zone) and held (held-object.onnx probability on the top non-console phone box).

  python scripts/texting_label_eval.py [--out D:/rtdms-data/texting-ir-clean/labels-v1/eval]
"""

import argparse
import csv
import json
import time
from pathlib import Path

import numpy as np
from texting_label_propose import DRIVER_X0, ROOT, make_detector

LABELS = Path("D:/rtdms-data/texting-ir-clean/labels-v1")
HELD = Path("D:/rtdms-data/texting-ir-clean/syndd-wide/direct-v1/held-object.onnx")
MIN_SCORE = 0.05
DEFAULT_THRESHOLD = 0.40  # configs/pipeline.yaml detector.conf.phone
SCORES = ("det_all", "det_noconsole", "held", "held_top3")


# ---- pure parts -------------------------------------------------------------------------------
def centre(box):
    return (box[0] + box[2]) / 2, (box[1] + box[3]) / 2


def console_zone(boxes, size, cell=0.06):
    """Zone (x0, y0, x1, y1) of the recurring false box. boxes: [(x1, y1, x2, y2)] of phone boxes
    on no_phone frames; size: (w, h). Centres are binned on a cell x cell grid (fraction of the
    frame); the most populated bin plus its 8 neighbours is the cluster. Zone = the cluster's
    boxes' median box (a box whose centre is inside it counts as console). None for no boxes."""
    if not boxes:
        return None
    w, h = size
    c = np.array([centre(b) for b in boxes]) / [w, h]
    cells = np.floor(c / cell).astype(int)
    keys, counts = np.unique(cells, axis=0, return_counts=True)
    near = np.abs(keys[:, None, :] - keys[None]).max(axis=2) <= 1
    best = keys[np.argmax((near * counts[None]).sum(axis=1))]
    pick = np.array(boxes, float)[np.abs(cells - best).max(axis=1) <= 1]
    return tuple(float(v) for v in np.median(pick, axis=0))


def in_zone(box, zone):
    cx, cy = centre(box)
    return zone is not None and zone[0] <= cx <= zone[2] and zone[1] <= cy <= zone[3]


def max_score(dets, zone=None):
    """dets: [(box, score)] -> max score outside `zone` (0 if none)."""
    return max((s for b, s in dets if not in_zone(b, zone)), default=0.0)


def auc(pos, neg):
    """ROC AUC with ties at 0.5 (Mann-Whitney). nan if a class is empty."""
    pos, neg = np.asarray(pos, float), np.asarray(neg, float)
    if not len(pos) or not len(neg):
        return float("nan")
    gt = (pos[:, None] > neg[None]).sum() + 0.5 * (pos[:, None] == neg[None]).sum()
    return float(gt / (len(pos) * len(neg)))


def threshold_at_fpr(neg, fpr):
    """Smallest threshold t (score >= t is positive) whose negative FPR <= fpr (just above the
    max negative if no negative value qualifies)."""
    neg = np.asarray(neg, float)
    for t in np.unique(neg):  # ascending candidates
        if (neg >= t).mean() <= fpr:
            return float(t)
    return float(np.nextafter(neg.max(), np.inf)) if len(neg) else float("inf")


def recall_at(pos, thr):
    pos = np.asarray(pos, float)
    return float((pos >= thr).mean()) if len(pos) else float("nan")


def recall_at_fpr(pos, neg, fpr):
    return recall_at(pos, threshold_at_fpr(neg, fpr))


def subject_bootstrap_auc(subjects, labels, scores, reps=1000, seed=0):
    """95 % CI of AUC resampling subjects. labels: 1 positive, 0 negative."""
    subjects, labels, scores = map(np.asarray, (subjects, labels, scores))
    names = np.unique(subjects)
    groups = {s: (scores[(subjects == s) & (labels == 1)], scores[(subjects == s) & (labels == 0)])
              for s in names}
    rng = np.random.default_rng(seed)
    vals = []
    for _ in range(reps):
        pick = rng.choice(names, len(names))
        v = auc(np.concatenate([groups[s][0] for s in pick]),
                np.concatenate([groups[s][1] for s in pick]))
        if not np.isnan(v):
            vals.append(v)
    return [float(np.percentile(vals, 2.5)), float(np.percentile(vals, 97.5))] if vals else None


def evaluate(rows, score, neg_labels, reps=1000):
    """rows: dicts with subject, label, <score>. Positive = held_phone."""
    use = [r for r in rows if r["label"] == "held_phone" or r["label"] in neg_labels]
    y = np.array([r["label"] == "held_phone" for r in use], int)
    s = np.array([float(r[score]) for r in use])
    subj = np.array([r["subject"] for r in use])
    pos, neg = s[y == 1], s[y == 0]
    t10 = threshold_at_fpr(neg, 0.10)
    return {
        "n_pos": int(len(pos)), "n_neg": int(len(neg)), "auc": auc(pos, neg),
        "auc_ci95": subject_bootstrap_auc(subj, y, s, reps),
        "recall@5%fpr": recall_at_fpr(pos, neg, 0.05),
        "recall@10%fpr": recall_at(pos, t10), "thr@10%fpr": t10,
        "at_default": {"thr": DEFAULT_THRESHOLD, "recall": recall_at(pos, DEFAULT_THRESHOLD),
                       "fpr": float((neg >= DEFAULT_THRESHOLD).mean())} if score.startswith("det")
        else None,
        "per_subject": {
            str(u): {"n_pos": int(((subj == u) & (y == 1)).sum()),
                     "recall@10%fpr": recall_at(s[(subj == u) & (y == 1)], t10),
                     "auc": auc(s[(subj == u) & (y == 1)], s[(subj == u) & (y == 0)])}
            for u in sorted(set(subj), key=lambda v: (len(v), v))},
    }


# ---- detector / held model (I/O) ----------------------------------------------------------------
def detect_all(det, cap, frame_idx):
    import cv2
    cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
    ok, frame = cap.read()
    if not ok:
        return None, None
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    h, w = gray.shape
    x0 = int(DRIVER_X0 * w)
    out = [((d.box.x1 + x0, d.box.y1, d.box.x2 + x0, d.box.y2), float(d.conf))
           for d in det.detect(cv2.cvtColor(gray[:, x0:], cv2.COLOR_GRAY2BGR))
           if d.cls == "phone" and d.conf >= MIN_SCORE]
    return gray, sorted(out, key=lambda d: -d[1])


def held_prob(net, gray, box):
    from texting_held_fit import crop
    try:
        image = crop(gray, box)
    except ValueError:
        return 0.0
    x = (image.astype(np.float32) / 255 - 0.45) / 0.225
    return float(net.run(None, {"gray3": np.repeat(x[None, None], 3, axis=1)})[0][0, 1])


def collect(out, rows, manifest, weights):
    """Run the detector on every frame; cache boxes in out/boxes.json."""
    import cv2
    cache = out / "boxes.json"
    if cache.exists():
        return json.loads(cache.read_text())
    det = make_detector(weights)
    boxes, caps = {}, {}
    for r in rows:
        video = manifest[r["id"]]["video"]
        cap = caps.setdefault(video, cv2.VideoCapture(str(ROOT / video)))
        gray, dets = detect_all(det, cap, int(manifest[r["id"]]["frame"]))
        boxes[r["id"]] = {"size": list(gray.shape[::-1]) if gray is not None else None,
                          "dets": dets}
    cache.write_text(json.dumps(boxes))
    return boxes


def main():
    import cv2
    import onnxruntime as ort
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--out", type=Path, default=LABELS / "eval")
    ap.add_argument("--weights", type=Path, default=Path("models/det_v2d_ir_512.onnx").resolve())
    args = ap.parse_args()
    out = args.out
    out.mkdir(parents=True, exist_ok=True)
    start = time.perf_counter()
    with (LABELS / "labels.csv").open(newline="") as f:
        rows = [r for r in csv.DictReader(f) if r["label"] != "unclear"]
    with (LABELS / "manifest.csv").open(newline="") as f:
        manifest = {r["id"]: r for r in csv.DictReader(f)}
    boxes = collect(out, rows, manifest, args.weights)
    rows = [r for r in rows if boxes[r["id"]]["dets"] is not None]
    size = tuple(boxes[rows[0]["id"]]["size"])
    cluster = [d[0] for r in rows if r["label"] == "no_phone"
               for d in boxes[r["id"]]["dets"][:1] if d[1] >= 0.15]
    zone = console_zone(cluster, size)
    net = ort.InferenceSession(str(HELD), providers=["CPUExecutionProvider"])
    caps = {}
    for r in rows:
        dets = boxes[r["id"]]["dets"]
        keep = [d for d in dets if not in_zone(d[0], zone)]
        r["det_all"], r["det_noconsole"] = max_score(dets), max_score(dets, zone)
        r["held"] = r["held_top3"] = 0.0
        if keep:
            video = manifest[r["id"]]["video"]
            cap = caps.setdefault(video, cv2.VideoCapture(str(ROOT / video)))
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(manifest[r["id"]]["frame"]))
            _, frame = cap.read()
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            probs = [held_prob(net, gray, d[0]) for d in keep[:3]]
            r["held"], r["held_top3"] = probs[0], max(probs)
    with (out / "scores.csv").open("w", newline="") as f:
        wr = csv.DictWriter(f, ["id", "subject", "label", *SCORES], extrasaction="ignore")
        wr.writeheader()
        wr.writerows(rows)
    summary = {"console_zone_xyxy": zone, "frame_size": list(size), "n_zone_boxes": len(cluster),
               "default_threshold": DEFAULT_THRESHOLD, "scores": {}}
    for name, negs in (("all_negatives", {"lookalike_held", "no_phone"}),
                       ("lookalike_only", {"lookalike_held"})):
        summary["scores"][name] = {s: evaluate(rows, s, negs) for s in SCORES}
    summary["runtime_s"] = time.perf_counter() - start
    (out / "summary.json").write_text(json.dumps(summary, indent=1))
    print(json.dumps({"zone": zone, "runtime_s": summary["runtime_s"]}))


if __name__ == "__main__":
    main()
