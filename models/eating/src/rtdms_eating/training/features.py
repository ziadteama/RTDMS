"""Cache pooled features and logits from frozen frame models."""

import csv
import hashlib
import json
from collections import defaultdict
from copy import copy
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch
from torch.utils.data import Subset

from rtdms_eating import CLASSES
from rtdms_eating.datasets.dataset import ManifestDataset
from rtdms_eating.models.mobilenet import FrameWithFeatures, build_model
from rtdms_eating.training.folds import load_folds, training_drivers
from rtdms_eating.training.train import frame_loader
from rtdms_eating.windows import FEATURE_DIM


def extract_features(
    checkpoint: Path | None,
    manifest: Path,
    out: Path,
    *,
    root: Path | None = None,
    batch_size: int = 128,
    workers: int = 4,
    device: str = "cuda",
    oof: Path | None = None,
    fold_checkpoints: dict[int, Path] | None = None,
) -> Path:
    dataset = ManifestDataset(manifest, root or manifest.parent, include_unlabelled=True)
    if not len(dataset):
        raise ValueError(f"{manifest}: empty manifest")
    if oof is None:
        if checkpoint is None or fold_checkpoints:
            raise ValueError("Expected one frame checkpoint for standard extraction")
        jobs = [(None, checkpoint, [], np.arange(len(dataset)))]
    else:
        if checkpoint is not None:
            raise ValueError("OOF extraction uses fold checkpoints only")
        folds = load_folds(oof, training_drivers(dataset.rows))
        if fold_checkpoints is None or folds.keys() != fold_checkpoints.keys():
            raise ValueError(f"Expected one checkpoint for each fold: {sorted(folds)}")
        driver_fold = {driver: fold for fold, drivers in folds.items() for driver in drivers}
        indices = defaultdict(list)
        for i, row in enumerate(dataset.rows):
            indices[driver_fold[row["driver"]]].append(i)
        jobs = [
            (fold, fold_checkpoints[fold], drivers, np.asarray(indices[fold]))
            for fold, drivers in folds.items()
        ]
    target = torch.device(device)
    out.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out) as directory:
        staged = Path(directory)
        features = np.lib.format.open_memmap(
            staged / "features.npy",
            mode="w+",
            dtype=np.float16,
            shape=(len(dataset), FEATURE_DIM),
        )
        logits = np.lib.format.open_memmap(
            staged / "logits.npy",
            mode="w+",
            dtype=np.float32,
            shape=(len(dataset), len(CLASSES)),
        )
        metadata: dict = {"feature_dim": FEATURE_DIM}
        fold_metadata = {}
        try:
            for fold, path, drivers, rows in jobs:
                sha256, model, loader = _load_extractor(
                    path, dataset, rows, batch_size, workers, target, drivers
                )
                offset = 0
                with torch.inference_mode():
                    for images, _ in loader:
                        scores, pooled = model(images.to(target, non_blocking=True))
                        stop = offset + len(images)
                        features[rows[offset:stop]] = pooled.cpu().numpy()
                        logits[rows[offset:stop]] = scores.cpu().numpy()
                        offset = stop
                del model, loader
                if fold is None:
                    metadata["frame_checkpoint_sha256"] = sha256
                else:
                    fold_metadata[fold] = {
                        "checkpoint": str(path.resolve()),
                        "sha256": sha256,
                        "held_out_drivers": sorted(drivers),
                    }
            features.flush()
            logits.flush()
        finally:
            del features, logits
        if oof is not None:
            metadata["oof_folds"] = fold_metadata
        with (staged / "index.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[*dataset.rows[0], "row"])
            writer.writeheader()
            writer.writerows({**row, "row": i} for i, row in enumerate(dataset.rows))
        (staged / "metadata.json").write_text(
            json.dumps(metadata, indent=2) + "\n", encoding="utf-8"
        )
        for name in ("features.npy", "logits.npy", "index.csv", "metadata.json"):
            (staged / name).replace(out / name)
    return out


def _load_extractor(
    checkpoint: Path,
    dataset: ManifestDataset,
    rows: np.ndarray,
    batch_size: int,
    workers: int,
    target: torch.device,
    held_out: list[str],
):
    with checkpoint.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        state = torch.load(stream, map_location="cpu", weights_only=True)
    if tuple(state["labels"]) != CLASSES:
        raise ValueError(f"{checkpoint}: unexpected class order")
    if held_out and set(state.get("metadata", {}).get("excluded_train_drivers", [])) != set(
        held_out
    ):
        raise ValueError(f"{checkpoint}: recorded training exclusions do not match the fold")
    cfg = state["config"]
    dataset = copy(dataset)
    dataset.image_size = cfg["image_size"]
    dataset.mean = tuple(cfg["mean"])
    dataset.std = tuple(cfg["std"])
    model = build_model(pretrained=False, dropout=cfg["dropout"])
    model.load_state_dict(state["model"])
    model = FrameWithFeatures(model).to(target).eval()
    loader = frame_loader(Subset(dataset, rows), batch_size, workers, target)
    return sha256, model, loader


class FeatureCache:
    def __init__(self, path: Path):
        self.path = path
        self.features = np.load(path / "features.npy", mmap_mode="r")
        with (path / "index.csv").open(newline="", encoding="utf-8-sig") as stream:
            self.rows = list(csv.DictReader(stream))
        self.metadata = json.loads((path / "metadata.json").read_text(encoding="utf-8"))
        if self.features.shape != (len(self.rows), FEATURE_DIM) or any(
            int(row["row"]) != i for i, row in enumerate(self.rows)
        ):
            raise ValueError(f"{path}: feature array and index disagree")
