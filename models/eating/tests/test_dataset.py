import csv
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch

from rtdms_eating import CLASSES
from rtdms_eating.config import load_train_config
from rtdms_eating.datasets.dataset import ManifestDataset, augment

CONFIG = Path(__file__).resolve().parents[1] / "configs" / "train.yaml"


def test_manifest_dataset(tmp_path: Path) -> None:
    manifest = tmp_path / "frames.csv"
    for index in range(4):
        image = np.full((224, 224), index * 60, dtype=np.uint8)
        assert cv2.imwrite(str(tmp_path / f"{index}.jpg"), image)
    with manifest.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("path", "label"))
        writer.writerows((f"{i}.jpg", label) for i, label in enumerate((*CLASSES, "UNLABELLED")))
    with pytest.raises(ValueError, match="UNLABELLED"):
        ManifestDataset(manifest, tmp_path)
    ds = ManifestDataset(manifest, tmp_path, include_unlabelled=True)
    assert [ds[i][1] for i in range(len(ds))] == [0, 1, 2, -1]
    image, label = ds[0]
    assert image.shape == (3, 224, 224)
    assert image.dtype == torch.float32
    assert label == 0
    torch.testing.assert_close(image[:, 0, 0], -torch.tensor(ds.mean) / torch.tensor(ds.std))
    assert cv2.imwrite(str(tmp_path / "0.jpg"), np.zeros((50, 50), dtype=np.uint8))
    with pytest.raises(ValueError, match="224x224"):
        ds[0]


def test_augmentation_seed_and_range() -> None:
    cfg = load_train_config(CONFIG).augmentation
    image = np.random.default_rng(9).integers(0, 256, (224, 224), dtype=np.uint8)
    active = dict.fromkeys(cfg, 1.0)
    result = augment(image, active, np.random.default_rng(42))
    assert result.shape == image.shape
    assert result.dtype == np.uint8
    assert 0 <= result.min() <= result.max() <= 255
    np.testing.assert_array_equal(result, augment(image, active, np.random.default_rng(42)))
    off = dict.fromkeys(cfg, 0.0)
    np.testing.assert_array_equal(image, augment(image, off, np.random.default_rng(42)))
    for name in cfg:
        enabled = off | {name: 1.0}
        assert np.any(augment(image, enabled, np.random.default_rng(42)) != image)
        np.testing.assert_array_equal(
            image, augment(image, enabled | {name: 0.0}, np.random.default_rng(42))
        )
