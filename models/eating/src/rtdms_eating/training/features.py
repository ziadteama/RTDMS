"""Cache pooled frame features and logits from a single frozen forward pass."""

import csv
import hashlib
import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import torch

from rtdms_eating import CLASSES
from rtdms_eating.datasets.dataset import ManifestDataset
from rtdms_eating.models.mobilenet import FrameWithFeatures, build_model
from rtdms_eating.training.train import frame_loader
from rtdms_eating.windows import FEATURE_DIM


def extract_features(
    checkpoint: Path,
    manifest: Path,
    out: Path,
    *,
    root: Path | None = None,
    batch_size: int = 128,
    workers: int = 4,
    device: str = "cuda",
) -> Path:
    with checkpoint.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        state = torch.load(stream, map_location="cpu", weights_only=True)
    if tuple(state["labels"]) != CLASSES:
        raise ValueError(f"{checkpoint}: unexpected class order")
    cfg = state["config"]
    dataset = ManifestDataset(
        manifest,
        root or manifest.parent,
        include_unlabelled=True,
        image_size=cfg["image_size"],
        mean=tuple(cfg["mean"]),
        std=tuple(cfg["std"]),
    )
    if not len(dataset):
        raise ValueError(f"{manifest}: empty manifest")
    model = build_model(pretrained=False, dropout=cfg["dropout"])
    model.load_state_dict(state["model"])
    target = torch.device(device)
    model = FrameWithFeatures(model).to(target).eval()
    loader = frame_loader(dataset, batch_size, workers, target)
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
        offset = 0
        with torch.inference_mode():
            for images, _ in loader:
                scores, pooled = model(images.to(target, non_blocking=True))
                stop = offset + len(images)
                features[offset:stop] = pooled.cpu().numpy()
                logits[offset:stop] = scores.cpu().numpy()
                offset = stop
        features.flush()
        logits.flush()
        del features, logits
        with (staged / "index.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=[*dataset.rows[0], "row"])
            writer.writeheader()
            writer.writerows({**row, "row": i} for i, row in enumerate(dataset.rows))
        (staged / "metadata.json").write_text(
            json.dumps({"frame_checkpoint_sha256": sha256, "feature_dim": FEATURE_DIM}) + "\n",
            encoding="utf-8",
        )
        for name in ("features.npy", "logits.npy", "index.csv", "metadata.json"):
            (staged / name).replace(out / name)
    return out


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
