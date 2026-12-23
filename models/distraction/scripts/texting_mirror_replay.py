"""Development only. Continuous Drive&Act mirror replay assuming valid face, no actuators."""

import argparse
import hashlib
import json
import zipfile
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
from dms_fusion import decide
from texting_events import summarize
from texting_pilot import preprocess

from rtdms_distraction.texting import Texting


def evidence(pair):
    if not np.isfinite(pair).all():
        return None
    y, x = np.unravel_index(np.argmax(pair[0]), pair[0].shape)
    near = pair[1, max(y - 5, 0) : y + 6, max(x - 5, 0) : x + 6].max()
    return float(np.sqrt(pair[0, y, x] * near))


def infer(file, session, step, scale):
    cap = cv2.VideoCapture(str(file))
    try:
        n = 0
        while cap.grab():
            if n % step == 0:
                ok, im = cap.retrieve()
                if not ok:
                    raise ValueError("decode")
                gray = cv2.cvtColor(im, cv2.COLOR_BGR2GRAY)
                if scale > 1:
                    small = cv2.resize(
                        gray, None, fx=1 / scale, fy=1 / scale, interpolation=cv2.INTER_AREA
                    )
                    gray = cv2.resize(small, gray.shape[::-1])
                crop = preprocess(gray)
                if np.ptp(crop) < 8:
                    yield n, None
                else:
                    x = np.pad(crop, ((0, 2), (0, 0))).astype(np.float32) / 127.5 - 1
                    logits = session.run(None, {"grey": x[None, None]})[0][0]
                    yield n, evidence(1 / (1 + np.exp(-logits.clip(-60, 60))))
            n += 1
        if not n or n != int(cap.get(cv2.CAP_PROP_FRAME_COUNT)):
            raise ValueError("truncated file")
    finally:
        cap.release()


def score(video, stamps, trace, high=0.75):
    tracker = Texting(high=high, low=0.6 * high)
    onset = []
    on = False
    available = []
    for frame, p in trace:
        t = stamps[frame]
        result = None if p is None else (t, p, True)
        flag, prob = tracker.step(t, p is not None, result)
        current = "phone texting" in decide(phone={"texting": flag, "p_texting": prob}).reasons
        if current and not on:
            onset.append(frame)
        on = current
        available.append(prob is not None)
    frames = np.array([i for i, p in trace])
    available = np.array(available)
    windows = []
    occupied = np.zeros(len(stamps), np.uint16)
    for ev in video["events"].values():
        for a, b in ev["spans"]:
            occupied[a:b] += 1
    for ev in video["events"].values():
        action = ev["activity"]
        positive = action == "interacting_with_phone"
        spans = ev["spans"]
        duration = 0.0
        selected = np.zeros(len(trace), bool)
        hits = []
        for a, b in spans:
            if np.any(occupied[a:b] > 1):
                raise ValueError("ambiguous overlap")
            duration += stamps[b] - stamps[a]
            selected |= (frames >= a) & (frames < b)
            hits.extend(i for i in onset if a <= i < b)
        latency = float(stamps[hits[0]] - stamps[spans[0][0]]) if hits else None
        windows.append(
            dict(
                positive=positive,
                action=action,
                duration=float(duration),
                alerts=len(hits),
                delay=latency,
                ticks=int(selected.sum()),
                available=int(available[selected].sum()),
            )
        )
    return windows


def run(root, scale):
    cv2.setNumThreads(1)
    folder = root / "pilot-roi"
    model = folder / "locator.onnx"
    digest = hashlib.sha256(model.read_bytes()).hexdigest()
    if digest != json.loads((folder / "calibrated.json").read_text())["export"]["sha256"]:
        raise ValueError("model changed")
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = 1
    cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(model), cfg, providers=["CPUExecutionProvider"])
    rows = []
    cache = folder / f"dev-{digest[:16]}-scale-{scale}"
    cache.mkdir(exist_ok=True)
    with zipfile.ZipFile(root / "inner_mirror.zip") as archive:
        for name, video in json.loads((root / "index.json").read_text()).items():
            if video["split"] != "val":
                continue
            stamps = np.fromstring(archive.read(name[:-3] + "timestamps").decode(), sep=" ")
            stamps -= stamps[0]
            stamps = np.append(stamps, stamps[-1] + np.median(np.diff(stamps)))
            dest = cache / (Path(name).stem + ".json")
            if not dest.exists():
                trace = list(infer(root / name, session, 3, scale))
                tmp = dest.with_suffix(".part")
                tmp.write_text(json.dumps(trace))
                tmp.replace(dest)
            trace = json.loads(dest.read_text())
            if abs(trace[-1][0] - len(stamps)) > 5:
                raise ValueError("timestamp count mismatch")
            rows += score(video, stamps, trace)
            print(len(trace), len(rows), flush=True)
    report = dict(
        scope="validation proxy, face assumed valid",
        scale=scale,
        stats=summarize(rows),
        false_by_activity=dict(
            Counter(r["action"] for r in rows if not r["positive"] for _ in range(r["alerts"]))
        ),
        positives=[r for r in rows if r["positive"]],
    )
    (cache / "scores.json").write_text(json.dumps(report, indent=2))
    print(report["stats"], report["false_by_activity"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("--scale", type=int, choices=[1, 2], default=1)
    args = p.parse_args()
    run(args.root, args.scale)
