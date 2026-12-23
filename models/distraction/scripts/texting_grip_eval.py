"""Offline proxy only. Calls and texting are not verified phone-in-hand annotations."""

import json

import numpy as np
from texting_events import summarize
from texting_grip import ROOT
from texting_pose_trial import events
from texting_wide_data import OUT, records


def paired(p, gap, valid):
    valid = valid & np.isfinite(p) & (p >= 0) & (p <= 1)
    observed = np.isfinite(gap) & (gap >= 0)
    near = observed & (gap <= 0.30)
    # Offline evidence score only. Missing pose leaves phone evidence unchanged.
    factor = np.where(near, 1.25, np.where(observed, 0.75, 1.0))
    return {
        "phone": (p, valid),
        "wrist": (np.where(near, p, 0.0), valid & ((p < 0.15) | observed)),
        "optional_pose": (np.minimum(p * factor, 1.0), valid),
    }


def replay(control=False):
    data = {}
    for i, v in enumerate(records("val")):
        if control:
            with (
                np.load(OUT / f"phone-v1/val-{i}.npz") as z,
                np.load(OUT / f"val-mask-{i}.npz") as mask,
            ):
                t = z["t"]
                if (
                    not np.array_equal(t, mask["time"])
                    or z["source"].item() != v["file"]
                    or mask["source"].item() != v["file"]
                ):
                    raise ValueError("misaligned")
                cases = {"phone_face_only": (z["phone"], mask["valid"].astype(bool))}
        else:
            with np.load(ROOT / f"val-{i}.npz") as z:
                if z["source"].item() != v["file"]:
                    raise ValueError("source drift")
                t = z["t"]
                cases = paired(z["p"], z["gap"], z["valid"])
        for name, (score, ok) in cases.items():
            for row, event in zip(events(v, t, score, ok, (2, 3, 5, 6)), v["events"], strict=True):
                row["label"] = event[2]
                data.setdefault(name, []).append(row)
    result = {}
    for name, rows in data.items():
        result[name] = summarize(rows)
        for label, ids in [("calls", (2, 3)), ("texting", (5, 6))]:
            subset = [r for r in rows if r["label"] in ids]
            result[name][label] = [sum(r["alerts"] > 0 for r in subset), len(subset)]
    return result


if __name__ == "__main__":
    report = json.dumps(replay(), indent=2, allow_nan=False)
    (ROOT / "optional-pose.json").write_text(report)
    print(report)
