import runpy
from pathlib import Path

import cv2
import numpy as np
import pytest

from rtdms_eating.config import load_train_config
from rtdms_eating.datasets.dataset import ManifestDataset
from rtdms_eating.datasets.prepare_data import FRAME_FIELDS, SEGMENT_FIELDS, read_csv, write_csv
from rtdms_eating.training.train import source_class_weights

ROOT = Path(__file__).resolve().parents[1]


def test_merge_and_load_crops(tmp_path: Path) -> None:
    script = runpy.run_path(str(ROOT / "scripts" / "merge_manifests.py"))
    old, new, ebdd, merged = (tmp_path / name for name in ("v2", "v3", "v3_ebdd", "v3_merged"))
    entries = ((old, "syndd", 24), (new, "eatsense", 220), (ebdd, "ebdd", 120))
    for root, source, pixel in entries:
        root.mkdir()
        assert cv2.imwrite(str(root / "crop.png"), np.full((224, 224), pixel, dtype=np.uint8))
        driver = f"{source}_1"
        row = {"path": "crop.png", "source": source, "driver": driver, "label": "EATING"}
        for name in script["MANIFESTS"]:
            fields = FRAME_FIELDS if name != "segments" else SEGMENT_FIELDS
            if name == "segments" and root == old:
                fields = [field for field in fields if field not in ("source", "kind")]
            write_csv(root / f"{name}.csv", fields, [{key: row.get(key, "") for key in fields}])
    script["merge_manifests"]([old, new, ebdd], merged)
    dataset = ManifestDataset(merged / "frames_train.csv", merged)
    legacy = ManifestDataset(old / "frames_train.csv", old)
    assert len(dataset) == 3
    for i, (root, source, pixel) in enumerate(entries):
        image, label = dataset[i]
        assert dataset.rows[i]["source"] == source
        assert Path(dataset.rows[i]["root"]) == root
        assert image[0].mean().item() == pytest.approx((pixel / 255 - 0.485) / 0.229)
        assert label == 1
    assert legacy[0][0].equal(dataset[0][0])
    assert [row["source"] for row in read_csv(merged / "segments.csv")] == [
        "syndd",
        "eatsense",
        "ebdd",
    ]


def test_source_class_balanced_weights() -> None:
    cfg = load_train_config(ROOT / "configs" / "train_v3.yaml")
    assert cfg.sampler == "source_class_balanced"
    rows = [
        {"source": "syndd", "label": "NORMAL"},
        {"source": "syndd", "label": "NORMAL"},
        {"source": "syndd", "label": "EATING"},
        {"source": "eatsense", "label": "NORMAL"},
        {"source": "eatsense", "label": "DRINKING"},
    ]
    assert source_class_weights(rows, cfg.source_weights) == [0.5, 0.5, 1, 1, 1]
    assert source_class_weights(rows, {"syndd": 3}) == [1.5, 1.5, 3, 1, 1]
    with pytest.raises(ValueError, match="requires a source"):
        source_class_weights([{"label": "NORMAL"}], {})
