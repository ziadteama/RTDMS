"""Offline export and replay on original validation timelines only."""

import hashlib
import json
from concurrent.futures import ThreadPoolExecutor

import numpy as np
import onnxruntime as ort
from texting_phone_eval import search
from texting_select import load
from texting_wide_data import OUT, clean
from texting_wide_masks import stream

from rtdms_distraction.texting_phone import scores

ROOT = OUT / "phone-head"


def export_head():
    import torch
    from texting_phone_head import build, export

    net = build(OUT / "large/best.pt")
    net.head.load_state_dict(torch.load(ROOT / "epoch-6.pt", map_location="cpu", weights_only=True))
    net.eval()
    path = export(net, ROOT / "joint.onnx")
    session = make_session(path)
    x = torch.randn(3, 1, 192, 256, generator=torch.Generator().manual_seed(411))
    with torch.no_grad():
        ref = net(x)
    errors = [
        float(np.max(abs(a.numpy() - b)))
        for a, b in zip(ref, session.run(None, {"grey": x.numpy()}), strict=True)
    ]
    if not all(e < 0.001 for e in errors):
        raise ValueError(errors)
    digest = hashlib.sha256(path.read_bytes()).hexdigest()
    report = dict(sha256=digest, bytes=path.stat().st_size, max_abs_errors=errors)
    (ROOT / "export.json").write_text(json.dumps(report, indent=2))
    print(report, flush=True)
    return digest


def make_session(path):
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = cfg.inter_op_num_threads = 1
    return ort.InferenceSession(str(path), cfg, providers=["CPUExecutionProvider"])


def replay(job):
    i, (v, t, original, valid), digest = job
    path = ROOT / f"val-{i}-{digest[:16]}.npz"
    if not path.exists():
        clock, frames = stream(v)
        if not np.array_equal(clock, t):
            raise ValueError("clock")
        net = make_session(ROOT / "joint.onnx")
        pieces = []
        for j in range(0, len(t), 24):
            x = (clean(frames[j : j + 24].copy()).astype(np.float32) / 255 - 0.45) / 0.225
            pieces.append(scores(net.run(None, {"grey": x[:, None]})))
        p, q = (np.concatenate(z) for z in zip(*pieces, strict=True))
        with path.with_suffix(".part").open("wb") as f:
            np.savez(f, source=v["file"], t=t, p=p, q=q, sha=digest)
        path.with_suffix(".part").replace(path)
    with np.load(path) as z:
        if (
            z["sha"].item() != digest
            or z["source"].item() != v["file"]
            or not np.array_equal(z["t"], t)
        ):
            raise ValueError("cache drift")
        delta = float(np.max(abs(z["p"] - original)))
        if not delta < 0.001:
            raise ValueError(f"action drift {delta}")
        print(i, delta, flush=True)
        return (v, t, z["p"], valid), (z["q"], None)


def run():
    digest = export_head()
    data = load("val", "large")
    with ThreadPoolExecutor(4) as pool:
        videos, phones = zip(
            *pool.map(replay, [(i, row, digest) for i, row in enumerate(data)]), strict=True
        )
    rows = search(videos, phones)
    (ROOT / "comparison.json").write_text(json.dumps(rows, indent=2))


if __name__ == "__main__":
    run()
