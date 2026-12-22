"""Part 1, face: eye state on CEW (eyes closed = positive), every model on the same frozen split.

Data: CEW (Closed Eyes in the Wild, Song et al. 2014), the 100x100 face set
(dataset_B_FacialImages: 1,192 ClosedFace, 1,231 OpenFace), downloaded 13 Dec 2026 from the
dataset's official page (Google Drive links) to D:/rtdms-data/cew. The Task 6 split files were
lost, so the split is rebuilt with the SAME sizes: stratified, seed 0, tuning 727 (358 closed,
369 open) / test 1,696 (834 closed, 862 open). Same sizes, not the same photos.
Preprocessing as Task 6: each 100x100 face padded (edge replicate, 50 px a side) and resized to
400x400 so the face detector sees a margin.

Rows (thresholds from the tuning split only; test scored once):
  MediaPipe + EAR, BEFORE calibration  the face package's default profile (models/face
                                       calibration.py: ear_open 0.30, ear_closed 0.10;
                                       close below openness 0.20 -> EAR < 0.14)
  MediaPipe + EAR, AFTER calibration   EAR threshold = best F1 on the tuning split
  MediaPipe eyeBlink blendshape        the landmarker's own blink score, 0.5 (before) / tuned (after)
  Haar cascades                        OpenCV haarcascade_eye: eyes open when >= 1 eye is found in
                                       the upper face; minNeighbors 3 (OpenCV default, before) /
                                       tuned (after)
A face the landmarker cannot find gives no closure (counted as 'open', the safe miss) and is
reported as a detection failure.

python face_eval.py   (venv with mediapipe + opencv-python) -> out/face.json
"""
from __future__ import annotations

import json
import random
import sys
import time
from pathlib import Path

import cv2
import numpy as np

HERE = Path(__file__).resolve().parent
FACE = HERE.parents[3] / "face"
sys.path.insert(0, str(FACE / "src"))
from dms_face import metrics as M  # noqa: E402

CEW = Path("D:/rtdms-data/cew/f100/dataset_B_FacialImages")
TASK = FACE / "models" / "face_landmarker.task"


def split():
    closed = sorted(p for p in (CEW / "ClosedFace").glob("*.jpg"))
    opened = sorted(p for p in (CEW / "OpenFace").glob("*.jpg"))
    rng = random.Random(0)
    rng.shuffle(closed)
    rng.shuffle(opened)
    nc, no = round(0.3 * len(closed)), round(0.3 * len(opened))
    tune = [(p, 1) for p in closed[:nc]] + [(p, 0) for p in opened[:no]]
    test = [(p, 1) for p in closed[nc:]] + [(p, 0) for p in opened[no:]]
    return tune, test


def prep(p):
    img = cv2.imread(str(p))
    img = cv2.copyMakeBorder(img, 50, 50, 50, 50, cv2.BORDER_REPLICATE)
    return cv2.resize(img, (400, 400), interpolation=cv2.INTER_LINEAR)


def mediapipe_scores(items):
    import mediapipe as mp
    from mediapipe.tasks import python as mpt
    from mediapipe.tasks.python import vision

    lm = vision.FaceLandmarker.create_from_options(vision.FaceLandmarkerOptions(
        base_options=mpt.BaseOptions(model_asset_path=str(TASK)),
        running_mode=vision.RunningMode.IMAGE, num_faces=1, output_face_blendshapes=True))
    ear, blink, ms = [], [], []
    for p, _ in items:
        img = prep(p)
        rgb = cv2.cvtColor(img, cv2.COLOR_BGR2RGB)
        t0 = time.perf_counter()
        res = lm.detect(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb))
        ms.append((time.perf_counter() - t0) * 1000)
        if not res.face_landmarks:
            ear.append(np.nan)
            blink.append(np.nan)
            continue
        pts = M.to_pixels(res.face_landmarks[0], 400, 400)
        r, l = M.both_ear(pts)
        ear.append(M.combine_ear(r, l))
        bs = {c.category_name: c.score for c in res.face_blendshapes[0]}
        blink.append((bs.get("eyeBlinkLeft", 0) + bs.get("eyeBlinkRight", 0)) / 2)
    lm.close()
    return np.array(ear, float), np.array(blink, float), float(np.median(ms))


def haar_counts(items, min_neighbors):
    casc = cv2.CascadeClassifier(cv2.data.haarcascades + "haarcascade_eye.xml")
    out, ms = [], []
    for p, _ in items:
        g = cv2.cvtColor(cv2.resize(cv2.imread(str(p)), (200, 200)), cv2.COLOR_BGR2GRAY)
        t0 = time.perf_counter()
        eyes = casc.detectMultiScale(g[:120], scaleFactor=1.1, minNeighbors=min_neighbors,
                                     minSize=(20, 20))
        ms.append((time.perf_counter() - t0) * 1000)
        out.append(len(eyes))
    return np.array(out), float(np.median(ms))


def metrics(y, pred, fails=0):
    y, pred = np.asarray(y, bool), np.asarray(pred, bool)
    tp, fp = int((pred & y).sum()), int((pred & ~y).sum())
    fn, tn = int((~pred & y).sum()), int((~pred & ~y).sum())
    pr = tp / (tp + fp) if tp + fp else None
    rc = tp / (tp + fn) if tp + fn else None
    f1 = 2 * pr * rc / (pr + rc) if pr and rc else 0.0
    r = lambda x: None if x is None else round(x, 3)  # noqa: E731
    return dict(images=len(y), TP=tp, FP=fp, FN=fn, TN=tn, accuracy=r((tp + tn) / len(y)),
                precision=r(pr), recall=r(rc), F1=r(f1),
                false_alarm_rate=r(fp / (fp + tn)) if fp + tn else None, detection_failures=fails)


def best(y, score, grid, closed_if_below=True):
    f1s = []
    for t in grid:
        pred = (score < t) if closed_if_below else (score >= t)
        f1s.append(metrics(y, np.nan_to_num(pred, nan=False))["F1"])
    i = int(np.argmax(f1s))
    return float(grid[i]), float(f1s[i])


def main():
    tune, test = split()
    yt = np.array([y for _, y in tune])
    ys = np.array([y for _, y in test])
    ear_t, blink_t, _ = mediapipe_scores(tune)
    ear_s, blink_s, mp_ms = mediapipe_scores(test)
    fails = int(np.isnan(ear_s).sum())
    rows = []

    def closed_below(score, thr):
        return np.where(np.isnan(score), False, score < thr)

    def closed_above(score, thr):
        return np.where(np.isnan(score), False, score >= thr)
    rows.append(dict(model="never alert (always 'open')", stage="baseline", threshold="-",
                     threshold_source="-", latency_ms="-", **metrics(ys, np.zeros(len(ys)))))
    rows.append(dict(model="MediaPipe + EAR", stage="before calibration", threshold=0.14,
                     threshold_source="face package default profile (ear_open 0.30, ear_closed 0.10, openness < 0.20)",
                     latency_ms=round(mp_ms, 2), **metrics(ys, closed_below(ear_s, 0.14), fails)))
    thr, vf1 = best(yt, ear_t, np.round(np.arange(0.05, 0.40, 0.005), 3))
    rows.append(dict(model="MediaPipe + EAR", stage="after calibration", threshold=thr,
                     threshold_source=f"best F1 on the 727 tuning photos (F1 {vf1})",
                     latency_ms=round(mp_ms, 2), **metrics(ys, closed_below(ear_s, thr), fails)))
    rows.append(dict(model="MediaPipe eyeBlink blendshape", stage="before (default 0.5)", threshold=0.5,
                     threshold_source="score midpoint, no tuning", latency_ms=round(mp_ms, 2),
                     **metrics(ys, closed_above(blink_s, 0.5), fails)))
    thr_b, vf1b = best(yt, blink_t, np.round(np.arange(0.05, 0.96, 0.01), 2), closed_if_below=False)
    rows.append(dict(model="MediaPipe eyeBlink blendshape", stage="after (tuned)", threshold=thr_b,
                     threshold_source=f"best F1 on the 727 tuning photos (F1 {vf1b})",
                     latency_ms=round(mp_ms, 2), **metrics(ys, closed_above(blink_s, thr_b), fails)))
    hs, h_ms = haar_counts(test, 3)
    rows.append(dict(model="Haar cascades (OpenCV haarcascade_eye)", stage="before (minNeighbors 3, OpenCV default)",
                     threshold="closed if 0 eyes", threshold_source="OpenCV default",
                     latency_ms=round(h_ms, 2), **metrics(ys, hs == 0)))
    best_mn = None
    for mn in (1, 2, 3, 4, 5, 6, 8, 10):
        ht, _ = haar_counts(tune, mn)
        f1 = metrics(yt, ht == 0)["F1"]
        if best_mn is None or f1 > best_mn[1]:
            best_mn = (mn, f1)
    hs2, h_ms2 = haar_counts(test, best_mn[0])
    rows.append(dict(model="Haar cascades (OpenCV haarcascade_eye)", stage="after (tuned)",
                     threshold=f"minNeighbors {best_mn[0]}",
                     threshold_source=f"best F1 on the 727 tuning photos (F1 {best_mn[1]})",
                     latency_ms=round(h_ms2, 2), **metrics(ys, hs2 == 0)))
    out = dict(data=str(CEW), split=dict(seed=0, tuning=len(tune), tuning_closed=int(yt.sum()),
                                         test=len(test), test_closed=int(ys.sum())),
               ear_test_mean=dict(closed=round(float(np.nanmean(ear_s[ys == 1])), 4),
                                  open=round(float(np.nanmean(ear_s[ys == 0])), 4)),
               rows=rows)
    (HERE / "out").mkdir(exist_ok=True)
    (HERE / "out" / "face.json").write_text(json.dumps(out, indent=1))
    for r in rows:
        print(f"{r['model'][:40]:40s} {r['stage'][:28]:28s} thr {r['threshold']} TP {r['TP']} FP {r['FP']} "
              f"FN {r['FN']} TN {r['TN']} acc {r['accuracy']} P {r['precision']} R {r['recall']} F1 {r['F1']}")
    print("split", out["split"], "fails", fails, "EAR mean", out["ear_test_mean"])


if __name__ == "__main__":
    main()
