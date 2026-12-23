"""Fixed validation sweep on cached evidence. Keep the prespecified 0.75 as primary."""

import argparse
import json
import zipfile
from pathlib import Path

import numpy as np
from texting_events import summarize
from texting_mirror_replay import score


def inspect(root, scale):
    folder = root / "pilot-roi"
    digest = json.loads((folder / "calibrated.json").read_text())["export"]["sha256"]
    cache = folder / f"dev-{digest[:16]}-scale-{scale}"
    groups = {h: [] for h in (0.25, 0.5, 0.75, 0.9)}
    total = 0.0
    with zipfile.ZipFile(root / "inner_mirror.zip") as archive:
        for name, video in json.loads((root / "index.json").read_text()).items():
            if video["split"] != "val":
                continue
            trace = json.loads((cache / (Path(name).stem + ".json")).read_text())
            stamps = np.fromstring(archive.read(name[:-3] + "timestamps").decode(), sep=" ")
            stamps -= stamps[0]
            stamps = np.append(stamps, stamps[-1] + np.median(np.diff(stamps)))
            total += float(stamps[-1])
            for high, rows in groups.items():
                rows.extend(
                    dict(**r, driver=video["driver"]) for r in score(video, stamps, trace, high)
                )
    primary = groups[0.75]
    by_driver = [
        summarize([r for r in primary if r["driver"] == person])
        for person in sorted({r["driver"] for r in primary})
    ]
    report = dict(
        seconds=total,
        unknown_seconds=total - sum(r["duration"] for r in primary),
        by_driver=by_driver,
        grid={h: summarize(rows) for h, rows in groups.items()},
    )
    if report["grid"][0.75] != json.loads((cache / "scores.json").read_text())["stats"]:
        raise ValueError("rerun current replay scorer on complete cache first")
    (cache / "sensitivity.json").write_text(json.dumps(report, indent=2))
    print("scale", scale, "unlabeled seconds", round(report["unknown_seconds"], 1))
    for h, s in report["grid"].items():
        print(h, s["hits"], s["false_alarms"], round(s["per_hour"], 2), s["within_one_s"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    args = p.parse_args()
    for scale in (1, 2):
        inspect(args.root, scale)
