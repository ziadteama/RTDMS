"""Closed-set action intervals on raw SynDD. Detector never sees labels or boundaries."""

import argparse
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import cv2
import numpy as np
import onnxruntime as ort
from dms_fusion import decide
from texting_events import summarize
from texting_raw import targets
from texting_wide_data import OUT, clean, records
from texting_wide_masks import stream

from rtdms_distraction.texting import Texting


def session():
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    return ort.InferenceSession(
        str(OUT / "mirror.onnx"), options, providers=["CPUExecutionProvider"]
    )


def predict(net, frames):
    x = (clean(frames.copy()).astype(np.float32) / 255 - 0.45) / 0.225
    logits = net.run(None, {"grey": x[:, None]})[0]
    if not np.isfinite(logits).all():
        raise ValueError("nonfinite output")
    q = np.exp(logits - logits.max(1, keepdims=True))
    return q[:, 1:3].sum(1) / q.sum(1)


def process(job):
    split, i, v, digest = job
    file = OUT / f"{split}-{i}-{digest[:16]}.npz"
    if not file.exists():
        net = session()
        t, frames = stream(v)
        p = np.concatenate([predict(net, frames[k : k + 24]) for k in range(0, len(t), 24)])
        with file.with_suffix(".part").open("wb") as f:
            np.savez(f, t=t, p=p, source=v["file"], good=np.ptp(frames, axis=(1, 2)) >= 8)
        file.with_suffix(".part").replace(file)
    print("scored", i, flush=True)


def _clip_row(positive, label, driver, a, t, valid, keep, starts, active, strict):
    idxs = np.flatnonzero(keep)
    onset_hits = [k for k in starts if keep[k]]
    carried = bool(idxs.size and active[int(idxs[0])] and int(idxs[0]) not in starts)
    live = [int(k) for k in idxs if active[int(k)]]
    if not positive:
        alerts = len(onset_hits) + int(carried)
        delay = (
            0.0
            if carried and not onset_hits
            else (float(t[onset_hits[0]] - a) if onset_hits else None)
        )
    elif strict:
        alerts = len(onset_hits)
        delay = float(t[onset_hits[0]] - a) if onset_hits else None
    else:
        alerts = len(onset_hits) + int(carried)
        if live and alerts == 0:
            alerts = 1
        if carried:
            delay = 0.0
        elif onset_hits:
            delay = float(t[onset_hits[0]] - a)
        elif live:
            delay = float(t[live[0]] - a)
        else:
            delay = None
    return dict(
        positive=positive,
        label=label,
        driver=driver,
        alerts=alerts,
        duration=float(keep.sum() / 5),
        ticks=int(keep.sum()),
        available=int(valid[keep].sum()),
        delay=delay,
    )


def summarize_video(v, t, p, valid, high, dwell, strict=False):
    state = Texting(high=high, low=high * 0.6, dwell=dwell)
    on = False
    starts = []
    active = []
    for i, (s, prob, ok) in enumerate(zip(t, p, valid, strict=True)):
        flag, value = state.step(float(s), bool(ok), (float(s), float(prob), True))
        now = "phone texting" in decide(phone={"texting": flag, "p_texting": value}).reasons
        if now and not on:
            starts.append(i)
        active.append(now)
        on = now
    assignment = targets(v["events"], t)
    rows = []
    for i, (a, _b, c) in enumerate(v["events"]):
        positive = c in (5, 6)
        # Never drop a known positive. Empty negatives have no verified exposure.
        keep = assignment == i
        if not positive and not keep.any():
            continue
        rows.append(_clip_row(positive, c, v["driver"], a, t, valid, keep, starts, active, strict))
    return rows


def evaluate(split, data, high, dwell):
    rows = []
    strict_rows = []
    for v, t, p, valid in data:
        rows += summarize_video(v, t, p, valid, high, dwell)
        strict_rows += summarize_video(v, t, p, valid, high, dwell, strict=True)
    return dict(
        split=split,
        threshold=high,
        dwell=dwell,
        stats=summarize(rows),
        strict_stats=summarize(strict_rows),
        by_driver=[
            summarize([r for r in rows if r["driver"] == d])
            for d in sorted({r["driver"] for r in rows})
        ],
        hands={k: summarize([r for r in rows if r["label"] == k]) for k in (5, 6)},
        false_labels=[r["label"] for r in rows if not r["positive"] for _ in range(r["alerts"])],
    )


def run(split, mode, workers):
    cv2.setNumThreads(1)
    digest = hashlib.sha256((OUT / "mirror.onnx").read_bytes()).hexdigest()
    if digest != json.loads((OUT / "export.json").read_text())["sha256"]:
        raise ValueError("model drift")
    if split == "test":
        lock = json.loads((OUT / "lock.json").read_text())
        if digest != lock["sha256"]:
            raise ValueError("test model differs from lock")
        grid = [(lock["threshold"], lock["dwell"])]
    else:
        grid = [
            (h, d)
            for d in [0.4, 0.6, 0.8]
            for h in [0.15, 0.25, 0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 0.95]
        ]
    videos = records(split, allow_test=True)
    if mode == "predict":
        with ThreadPoolExecutor(workers) as pool:
            list(pool.map(process, [(split, i, v, digest) for i, v in enumerate(videos)]))
        return
    data = []
    for i, v in enumerate(videos):
        with (
            np.load(OUT / f"{split}-{i}-{digest[:16]}.npz") as s,
            np.load(OUT / f"{split}-mask-{i}.npz") as mask,
        ):
            if (
                s["source"].item() != v["file"]
                or mask["backend"].item() != "litert"
                or mask["source"].item() != v["file"]
                or not np.array_equal(s["t"], mask["time"])
            ):
                raise ValueError("clock mismatch")
            data.append((v, s["t"], s["p"], mask["valid"] & s["good"]))
    results = []
    for h, d in grid:
        row = evaluate(split, data, h, d)
        s = row["stats"]
        print(
            h,
            d,
            s["hits"],
            s["positives"],
            s["false_alarms"],
            round(s["per_hour"], 3),
            round(s["within_one_s"], 3),
            round(s["available_ticks"], 3),
        )
        results.append(row)
    (OUT / f"{split}-results.json").write_text(json.dumps(results, indent=2))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("split", choices=["val", "test"])
    parser.add_argument("mode", choices=["predict", "score"])
    parser.add_argument("--workers", type=int, default=3)
    args = parser.parse_args()
    run(args.split, args.mode, args.workers)
