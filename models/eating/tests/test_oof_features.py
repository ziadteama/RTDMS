import csv
import json
from pathlib import Path

import cv2
import numpy as np
import pytest
import torch
from torch import nn

from rtdms_eating import CLASSES
from rtdms_eating.datasets.dataset import ManifestDataset
from rtdms_eating.training import features
from rtdms_eating.training.folds import load_folds, make_folds
from rtdms_eating.windows import FEATURE_DIM


def _manifest(path: Path, drivers: list[str], split: str = "train") -> Path:
    with path.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(("driver", "split", "path", "label", "video", "segment_id"))
        for i, driver in enumerate(drivers):
            writer.writerow((driver, split, "crop.png", CLASSES[i % len(CLASSES)], "vid", i))
    return path


def test_make_folds_is_disjoint_complete_and_deterministic(tmp_path):
    drivers = list("abcdefgh")
    manifest = _manifest(tmp_path / "frames_train.csv", drivers * 4)
    first = make_folds(manifest, tmp_path / "first")
    second = make_folds(manifest, tmp_path / "second")
    folds = load_folds(first, set(drivers))
    assert set(folds) == {0, 1, 2}
    assigned = [driver for held_out in folds.values() for driver in held_out]
    assert sorted(assigned) == drivers
    for name in ("fold_0.txt", "fold_1.txt", "fold_2.txt", "folds.json"):
        assert (first / name).read_bytes() == (second / name).read_bytes()
    summary = json.loads((first / "folds.json").read_text(encoding="utf-8"))
    for label in ("EATING", "DRINKING"):
        counts = [fold["segments"][label] for fold in summary["folds"].values()]
        assert max(counts) - min(counts) <= 2


def test_exclude_drivers_applies_only_to_training(tmp_path):
    drivers = ["b", "a", "b", "c"]
    train = _manifest(tmp_path / "frames_train.csv", drivers)
    val = _manifest(tmp_path / "frames_val.csv", drivers, split="val")
    excluded = frozenset({"b"})
    train_ds = ManifestDataset(train, tmp_path, train=True, exclude_drivers=excluded)
    val_ds = ManifestDataset(val, tmp_path, exclude_drivers=excluded)
    assert [row["driver"] for row in train_ds.rows] == ["a", "c"]
    assert train_ds.labels.tolist() == [1, 0]
    assert [row["driver"] for row in val_ds.rows] == drivers
    assert val_ds.labels.tolist() == [0, 1, 2, 0]


class TinyFrame(nn.Module):
    def __init__(self):
        super().__init__()
        self.features = nn.Conv2d(3, FEATURE_DIM, 1)
        self.avgpool = nn.AdaptiveAvgPool2d(1)
        self.classifier = nn.Linear(FEATURE_DIM, len(CLASSES))


def test_oof_routes_interleaved_rows_to_held_out_checkpoints(tmp_path, monkeypatch):
    drivers = ["b", "a", "b", "c", "a"]
    manifest = _manifest(tmp_path / "frames_train.csv", drivers)
    assert cv2.imwrite(str(tmp_path / "crop.png"), np.zeros((2, 2), dtype=np.uint8))
    monkeypatch.setattr(features, "build_model", lambda **_: TinyFrame())
    checkpoints = {}
    for fold, held_out in enumerate((["a", "c"], ["b"])):
        model = TinyFrame()
        with torch.no_grad():
            model.features.weight.zero_()
            model.features.bias.fill_(fold + 1)
            model.classifier.weight.zero_()
            model.classifier.bias.fill_(10 + fold)
        path = tmp_path / f"model_{fold}.pt"
        torch.save(
            {
                "model": model.state_dict(),
                "labels": list(CLASSES),
                "config": {"image_size": 2, "mean": [0] * 3, "std": [1] * 3, "dropout": 0},
                "metadata": {"excluded_train_drivers": held_out},
            },
            path,
        )
        checkpoints[fold] = path
        (tmp_path / f"fold_{fold}.txt").write_text("\n".join(held_out), encoding="utf-8")
    out = tmp_path / "cache"
    features.extract_features(
        None,
        manifest,
        out,
        oof=tmp_path,
        fold_checkpoints=checkpoints,
        batch_size=2,
        workers=0,
        device="cpu",
    )
    cache = features.FeatureCache(out)
    assert [row["driver"] for row in cache.rows] == drivers
    expected = np.array([2, 1, 2, 1, 1])
    np.testing.assert_array_equal(cache.features, np.repeat(expected[:, None], FEATURE_DIM, 1))
    scores = np.load(out / "logits.npy")
    np.testing.assert_array_equal(scores, np.repeat((expected + 9)[:, None], len(CLASSES), 1))
    assert cache.metadata["oof_folds"]["0"]["held_out_drivers"] == ["a", "c"]
    assert cache.metadata["oof_folds"]["1"]["checkpoint"] == str(checkpoints[1].resolve())
    with pytest.raises(ValueError, match="recorded training exclusions"):
        features.extract_features(
            None,
            manifest,
            out,
            oof=tmp_path,
            fold_checkpoints={0: checkpoints[1], 1: checkpoints[0]},
            workers=0,
            device="cpu",
        )


@pytest.mark.parametrize(
    ("held_out", "message"),
    [("c\n", "Uncovered training drivers"), ("a\nb\nc\n", "covered more than once")],
)
def test_oof_rejects_incorrect_driver_coverage(tmp_path, held_out, message):
    manifest = _manifest(tmp_path / "frames_train.csv", ["a", "b", "c"])
    (tmp_path / "fold_0.txt").write_text("a\n", encoding="utf-8")
    (tmp_path / "fold_1.txt").write_text(held_out, encoding="utf-8")
    with pytest.raises(ValueError, match=message):
        features.extract_features(None, manifest, tmp_path / "cache", oof=tmp_path, device="cpu")
