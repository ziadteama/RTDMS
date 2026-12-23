"""Check phone heatmap against external public annotations. No media outputs.

CC BY 4.0 Roboflow sources, grayscale resized for this diagnostic:
https://universe.roboflow.com/himanshis-workspace-eaqo0/dms_project-uoj4y/dataset/2
https://universe.roboflow.com/lable-hhkbv/adms_final_3-gzvfv/dataset/1
"""

import json
import random
from pathlib import Path

import cv2
import numpy as np
from texting_phone_compare import ROOT, make_session
from texting_wide_data import clean


def sample(folder, label, limit=160):
    paths = sorted((folder / "labels").glob("*.txt"))
    random.Random(12).shuffle(paths)
    images = {p.stem: p for p in (folder / "images").iterdir()}
    for f in paths:
        for line in f.read_text().splitlines():
            row = line.split()
            if len(row) == 5 and int(row[0]) == label:
                a, b, w, h = map(float, row[1:])
                yield images[f.stem], (a - w / 2, b - h / 2, a + w / 2, b + h / 2)
                limit -= 1
                if limit <= 0:
                    return
                break


def audit(session, folder, label):
    records = list(sample(folder, label))
    inside = above = above_inside = 0
    for j in range(0, len(records), 16):
        batch = records[j : j + 16]
        x = np.stack(
            [
                cv2.resize(cv2.imread(str(f), 0), (256, 192), interpolation=cv2.INTER_AREA)
                for f, _ in batch
            ]
        )
        x = (clean(x).astype(np.float32) / 255 - 0.45) / 0.225
        heat = session.run(["heatmap"], {"grey": x[:, None]})[0][:, 0]
        for (_, (left, t, r, b)), m in zip(batch, heat, strict=True):
            y, x0 = np.unravel_index(m.argmax(), m.shape)
            hit = bool(left <= x0 / 32 <= r and t <= y / 24 <= b)
            confident = bool(m.max() >= np.log(0.15 / 0.85))
            inside += hit
            above += confident
            above_inside += hit and confident
    return dict(
        samples=len(records), peak_inside=inside, above_015=above, above_inside=above_inside
    )


if __name__ == "__main__":
    model = make_session(ROOT / "joint.onnx")
    base = Path("D:/rtdms-data/public/roboflow")
    scores = {
        name: audit(model, base / name / "train", label)
        for name, label in [("dms_project", 3), ("adms_final_3", 4)]
    }
    print(scores)
    (ROOT / "external.json").write_text(json.dumps(scores, indent=2))
