"""SynDD validation diagnostic only. Oracle-valid input without real face gating."""

import argparse
import json
import subprocess
from pathlib import Path

import numpy as np
import onnxruntime as ort
from texting_events import replay, summarize
from texting_raw import FILTER

from rtdms_distraction.texting import Texting


def predict(session, video, start, seconds, device):
    # Decode directly from approved originals. No images written.
    command = [
        "ffmpeg",
        "-nostdin",
        "-v",
        "error",
        "-xerror",
        "-hwaccel",
        device,
        "-ss",
        str(start),
        "-i",
        str(video),
        "-t",
        str(seconds),
        "-an",
        "-vf",
        FILTER.replace("fps=2,", "fps=10,"),
        "-f",
        "rawvideo",
        "pipe:1",
    ]
    raw = subprocess.run(command, check=True, stdout=subprocess.PIPE).stdout
    gray = np.frombuffer(raw, np.uint8).reshape(-1, 72, 256)
    if abs(len(gray) - seconds * 10) > 1:
        raise ValueError("missing validation frames")
    tracker = Texting()
    for i, frame in enumerate(gray):
        t = start + (i + 0.5) / 10
        valid = np.ptp(frame) >= 8
        result = None
        if valid:
            x = (frame.astype(np.float32) - 127.5) / 127.5
            a, b = session.run(None, {"grey": x[None, None]})[0][0]
            p = float(1 / (1 + np.exp(np.clip(float(a - b), -80, 80))))
            # Control has no spatial head. This is an oracle-support experiment.
            result = (t, p, True)
        yield t, *tracker.step(t, valid, result)


def evaluate(root, source, device, limit):
    import hashlib

    ck = root / "control"
    model = ck / "control.onnx"
    meta = json.loads((ck / "parity.json").read_text())
    if hashlib.sha256(model.read_bytes()).hexdigest() != meta["hashes"][model.name]:
        raise ValueError("export drift")
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = 1
    cfg.inter_op_num_threads = 1
    cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(model), cfg, providers=["CPUExecutionProvider"])
    data = json.loads((root / "manifest.json").read_text())
    videos = [v for v in data["videos"].values() if v["split"] == "val"]
    rows = []
    skipped = 0
    tag = hashlib.sha256(
        model.read_bytes()
        + Path(__file__).read_bytes()
        + (root / "manifest.json").read_bytes()
        + device.encode()
    ).hexdigest()[:16]
    cache = ck / ("events-" + tag)
    cache.mkdir(exist_ok=True)
    for k, item in enumerate(videos[:limit]):
        dest = cache / f"{k}.json"
        if dest.exists():
            done = json.loads(dest.read_text())
            rows.extend(done["rows"])
            skipped += done["skipped"]
            continue
        offset, excluded = len(rows), skipped
        events = item["events"]
        for i, (a, b, c) in enumerate(events):
            if any(j != i and d < b and e > a for j, (d, e, _) in enumerate(events)):
                skipped += 1
                continue
            start = max(0, a - 1)
            ticks = predict(session, source / item["file"], start, b - start, device)
            rows.append(dict(**replay(ticks, a, b, c in (5, 6)), label=c, driver=item["driver"]))
        temp = dest.with_suffix(".part")
        temp.write_text(json.dumps(dict(rows=rows[offset:], skipped=skipped - excluded)))
        temp.replace(dest)
        print("completed videos up to", item["driver"], len(rows), flush=True)
    report = dict(
        scope="SynDD validation, oracle face and spatial support, independent intervals",
        skipped_overlapping=skipped,
        metrics=summarize(rows),
        by_driver=[
            summarize([r for r in rows if r["driver"] == d])
            for d in sorted({r["driver"] for r in rows})
        ],
        by_negative_class={
            c: sum(r["alerts"] for r in rows if r["label"] == c)
            for c in range(16)
            if c not in [5, 6]
        },
        sides={c: summarize([r for r in rows if r["label"] == c]) for c in [5, 6]},
    )
    print(report["metrics"])
    if not limit:
        (ck / "diagnostic.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    p.add_argument("source", type=Path)
    p.add_argument("--limit", type=int)
    p.add_argument("--device", choices=["cuda", "none"], default="none")
    args = p.parse_args()
    evaluate(args.root, args.source, args.device, args.limit)
