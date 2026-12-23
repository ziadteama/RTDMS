"""Validate ONNX on the four original public validation videos, with oracle face validity."""

import argparse
import json
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

import cv2
import numpy as np
from dms_fusion import decide
from texting_events import summarize

from rtdms_distraction.texting_context import ContextProbe


def run_one(root, name, video):
    if video["split"] != "val":
        raise ValueError("replay validation only")
    probe = ContextProbe(root / "context")
    with zipfile.ZipFile(root / "inner_mirror.zip") as z:
        stamps = np.fromstring(z.read(name[:-3] + "timestamps").decode(), sep=" ")
    stamps -= stamps[0]
    cap = cv2.VideoCapture(str(root / name))
    on = False
    starts = []
    valid = []
    frame = 0
    try:
        while cap.grab():
            if frame % 3 == 0:
                ok, img = cap.retrieve()
                if not ok or img.shape[:2] != (1024, 1280):
                    raise ValueError("invalid source frame")
                view = cv2.cvtColor(img[480:, 400:1200], cv2.COLOR_BGR2GRAY)
                flag, p = probe.step(stamps[frame], view, True)
                valid.append(p is not None)
                current = "phone texting" in decide(phone={"texting": flag, "p_texting": p}).reasons
                if current and not on:
                    starts.append(frame)
                on = current
            frame += 1
    finally:
        cap.release()
    if abs(frame - len(stamps)) > 1 or not any(valid):
        raise ValueError("decode or model failure")
    stamps = np.append(stamps, stamps[-1] + np.median(np.diff(stamps)))
    rows = []
    for ev in video["events"].values():
        if len(ev["spans"]) != 1:
            raise ValueError("requires one continuous span per validation event")
        a, b = ev["spans"][0]
        hits = [i for i in starts if a <= i < b]
        usable = valid[(a + 2) // 3 : (b + 2) // 3]
        rows.append(
            dict(
                positive=ev["activity"] == "interacting_with_phone",
                alerts=len(hits),
                delay=float(stamps[hits[0]] - stamps[a]) if hits else None,
                duration=float(stamps[b] - stamps[a]),
                ticks=len(usable),
                available=sum(usable),
                driver=video["driver"],
                action=ev["activity"],
            )
        )
    print("completed", frame, len(rows), flush=True)
    return rows


def run(root):
    cv2.setNumThreads(1)
    videos = json.loads((root / "index.json").read_text())
    with ThreadPoolExecutor(max_workers=3) as pool:
        jobs = [pool.submit(run_one, root, n, v) for n, v in videos.items() if v["split"] == "val"]
        rows = [r for job in jobs for r in job.result()]
    report = dict(
        scope="development thresholds, actual ONNX, face assumed valid",
        stats=summarize(rows),
        false=[r["action"] for r in rows if not r["positive"] for _ in range(r["alerts"])],
        by_driver=[
            summarize([r for r in rows if r["driver"] == d])
            for d in sorted({r["driver"] for r in rows})
        ],
    )
    print(report)
    (root / "context/onnx-replay.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    run(p.parse_args().root)
