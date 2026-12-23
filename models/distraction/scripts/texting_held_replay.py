"""Single-driver mirror diagnostic. Continuous replay, action labels only."""

import json

import numpy as np
import onnxruntime as ort
from texting_events import summarize
from texting_grip import ROOT as GRIP
from texting_grip_eval import paired
from texting_held_fit import crop
from texting_hold_index import ROOT
from texting_phone_replay import sha256
from texting_pose_trial import events
from texting_wide_data import OUT, clean, records
from texting_wide_masks import stream


def combine(p, gap, valid, q):
    supported = valid & np.isfinite(p) & (p >= 0) & (p <= 1)
    cases = paired(p, gap, supported)
    available = supported & ((p < 0.15) | (np.isfinite(q) & (q >= 0) & (q <= 1)))
    factor = np.where(p < 0.15, 1, 0.5 + q)
    result = {}
    for name in ("phone", "optional_pose"):
        score, ok = cases[name]
        result[name] = (score, ok)
        result[name + "_context"] = (np.minimum(1, score * factor), available)
    return result


def main():
    path = ROOT / "held-object.onnx"
    digest = sha256(path)
    if digest != json.loads((ROOT / "held-object.json").read_text())["sha256"]:
        raise ValueError("model changed")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 2
    net = ort.InferenceSession(str(path), options, providers=["CPUExecutionProvider"])
    rows = {}
    for i, v in enumerate(records("val")):
        with np.load(GRIP / f"val-{i}.npz") as z, np.load(OUT / f"phone-v1/val-{i}.npz") as box:
            t, p, gap, valid = z["t"], z["p"], z["gap"], z["valid"]
            if (
                any(f["source"].item() != v["file"] for f in (box, z))
                or not np.array_equal(t, box["t"])
                or not np.array_equal(p, box["phone"])
            ):
                raise ValueError("alignment")
            boxes = box["box"]
        file = ROOT / f"val-{i}-{digest[:16]}.npz"
        if file.exists():
            with np.load(file) as z:
                if z["source"].item() != v["file"] or not np.array_equal(t, z["t"]):
                    raise ValueError("cache drift")
                q = z["q"]
        else:
            times, gray = stream(v)
            if not np.array_equal(times, t):
                raise ValueError("clock")
            gray = clean(gray.copy())
            q = np.full(len(t), np.nan, np.float32)
            for k in np.flatnonzero(valid & (p >= 0.15)):
                b = boxes[k] * [256, 192, 256, 192]
                if not np.isfinite(b).all() or np.min(b[2:] - b[:2]) < 1:
                    continue
                image = crop(gray[k], b)
                x = (image.astype(np.float32) / 255 - 0.45) / 0.225
                q[k] = net.run(None, {"gray3": np.repeat(x[None, None], 3, axis=1)})[0][0, 1]
            del gray
            with file.with_suffix(".part").open("wb") as f:
                np.savez(f, t=t, q=q, source=v["file"])
            file.with_suffix(".part").replace(file)
        for key, (score, ok) in combine(p, gap, valid, q).items():
            rows.setdefault(key, []).extend(events(v, t, score, ok, (2, 3, 5, 6)))
        print(i, np.isfinite(q).sum(), flush=True)
    results = {name: summarize(r) for name, r in rows.items()}
    control = json.loads((GRIP / "optional-pose.json").read_text())
    for name in ("phone", "optional_pose"):
        if any(control[name][key] != val for key, val in results[name].items()):
            raise ValueError("control drift")
    (ROOT / "replay.json").write_text(json.dumps(results, indent=2, allow_nan=False))


if __name__ == "__main__":
    main()
