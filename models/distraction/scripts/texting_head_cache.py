"""Cache head pitch/yaw + face validity at the grip-v1 5 Hz ticks (val split only)."""

import argparse
import json
import time

import cv2
import numpy as np
from texting_wide_data import OUT, records
from texting_wide_masks import stream, valid

from rtdms_distraction.config import FaceMeshConfig
from rtdms_distraction.facemesh import FaceMesh

ROOT = OUT / "head-v1"
GRIP = OUT / "grip-v1"
CALL, TEXTING = (2, 3), (5, 6)


def check_alignment(t, ref):
    """Reject any tick clock that is not exactly the reference one."""
    if np.shape(t) != np.shape(ref) or not np.array_equal(t, ref):
        raise ValueError("tick clock mismatch")


def head_row(face):
    """(pitch, yaw, face_ok) in degrees; NaN angles when no face or no pose."""
    if face is None or face.pitch_deg is None or face.yaw_deg is None:
        return np.nan, np.nan, False if face is None else valid(face)
    return float(face.pitch_deg), float(face.yaw_deg), valid(face)


def make_mesh():
    cfg = FaceMeshConfig(
        backend="dms_face",
        dms_face_backend="litert",
        search_region=[0.10, 0, 0.8, 0.8],
        search_tile=0.6,
    )
    cam = np.array([[256.0, 0, 128.0], [0, 256.0, 96.0], [0, 0, 1.0]])
    return FaceMesh(cfg, 256, 192, cam)


def collect(i, v):
    """Returns seconds per tick, or None when the output already exists."""
    file = ROOT / f"val-{i}.npz"
    if file.exists():
        return None
    with np.load(GRIP / f"val-{i}.npz") as g:
        ref = g["t"]
        if g["source"].item() != v["file"]:
            raise ValueError("grip source drift")
    t, frames = stream(v)
    check_alignment(t, ref)
    mesh = make_mesh()
    start = time.perf_counter()
    try:
        rows = [head_row(mesh.process(x, float(s))) for s, x in zip(t, frames, strict=True)]
    finally:
        mesh.close()
    per = (time.perf_counter() - start) / len(t)
    pitch, yaw, ok = (np.asarray(c) for c in zip(*rows, strict=True))
    with file.with_suffix(".part").open("wb") as f:
        np.savez(
            f,
            t=t,
            pitch=pitch.astype(np.float32),
            yaw=yaw.astype(np.float32),
            face_ok=ok.astype(bool),
            source=v["file"],
        )
    file.with_suffix(".part").replace(file)
    return per


def labels(events, t):
    """Per-tick label from [start_s, end_s, label] events; -1 outside any event."""
    out = np.full(len(t), -1, int)
    for a, b, c in events:
        out[(t >= a) & (t < b)] = int(c)
    return out


def median(x):
    x = x[np.isfinite(x)]
    return float(np.median(x)) if len(x) else None, int(len(x))


def summarize(vids):
    agree, total = 0, 0
    groups = {"call": [], "texting": [], "other": []}
    for i, v in enumerate(vids):
        with (
            np.load(ROOT / f"val-{i}.npz") as h,
            np.load(GRIP / f"val-{i}.npz") as g,
            np.load(OUT / f"val-mask-{i}.npz") as m,
        ):
            check_alignment(h["t"], g["t"])
            check_alignment(h["t"], m["time"])
            agree += int((h["face_ok"] == m["valid"].astype(bool)).sum())
            total += len(h["t"])
            lab = labels(v["events"], h["t"])
            ok = h["face_ok"]
            pitch = np.where(ok, h["pitch"], np.nan)
            for name, sel in (
                ("call", np.isin(lab, CALL)),
                ("texting", np.isin(lab, TEXTING)),
                ("other", ~np.isin(lab, CALL + TEXTING)),
            ):
                groups[name].append(pitch[sel])
    stats = {}
    for name, parts in groups.items():
        med, n = median(np.concatenate(parts))
        stats[name] = {"median_pitch_deg": med, "n_ticks": n}
    return {"face_ok_agreement": agree / total, "ticks": total, "pitch": stats}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", type=int, help="process one val index (pilot)")
    parser.add_argument("--summary", action="store_true")
    args = parser.parse_args()
    cv2.setNumThreads(1)
    ROOT.mkdir(exist_ok=True)
    vids = records("val")
    if not args.summary:
        for i, v in enumerate(vids):
            if args.only is not None and i != args.only:
                continue
            per = collect(i, v)
            print(i, "skip" if per is None else f"{per:.3f} s/tick", flush=True)
    if args.only is None:
        (ROOT / "summary.json").write_text(json.dumps(summarize(vids), indent=1))
        print((ROOT / "summary.json").read_text())


if __name__ == "__main__":
    main()
