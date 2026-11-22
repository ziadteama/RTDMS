"""Train on timestamp windows restricted to a single labelled segment."""

from collections import defaultdict
from dataclasses import dataclass
from math import isfinite
from pathlib import Path

import numpy as np
import torch
import yaml
from torch import nn
from torch.utils.data import DataLoader, Dataset, WeightedRandomSampler

from rtdms_eating import CLASSES
from rtdms_eating.models.temporal_model import TemporalHead
from rtdms_eating.training.features import FeatureCache
from rtdms_eating.training.train import (
    _save_checkpoint,
    _validate,
    _write_history,
    select_device,
    write_json,
)
from rtdms_eating.windows import FEATURE_DIM, WindowSpec

EPS = 1e-8


@dataclass(frozen=True)
class SegmentFrames:
    times: np.ndarray
    rows: np.ndarray
    label: int


class SequenceDataset(Dataset):
    def __init__(
        self, cache: FeatureCache, spec: WindowSpec, stride_s: float = 0.4, *, train=False
    ):
        if not isfinite(stride_s) or stride_s <= 0:
            raise ValueError("stride_s must be finite and positive")
        self.cache = cache
        self.spec = spec
        self.train = train
        self.rng = np.random.default_rng(42)
        groups = defaultdict(list)
        for i, row in enumerate(cache.rows):
            if row["label"] in CLASSES and row["segment_id"]:
                key = tuple(row[name] for name in ("split", "driver", "video", "segment_id"))
                groups[key].append((float(row["t_s"]), i, CLASSES.index(row["label"])))

        self.windows: list[tuple[SegmentFrames, float, np.ndarray]] = []
        for samples in groups.values():
            times, rows, labels = map(np.asarray, zip(*sorted(samples), strict=True))
            if len(set(labels)) != 1 or not np.isfinite(times).all():
                raise ValueError("Expected one label and finite timestamps per segment")
            group = SegmentFrames(times, rows, int(labels[0]))
            first_end = times[0] + spec.span
            count = max(0, int(np.floor((times[-1] - first_end + EPS) / stride_s)) + 1)
            for index in range(count):
                end = first_end + index * stride_s
                indices = spec.indices(times, end)
                if indices is not None:
                    self.windows.append((group, end, group.rows[indices]))
        if not self.windows:
            raise ValueError(f"{cache.path}: no complete labelled windows")
        self.labels = np.array([group.label for group, _, _ in self.windows])
        if train:
            sums = np.zeros(FEATURE_DIM, dtype=np.float64)
            squares = sums.copy()
            for start in range(0, len(cache.rows), 4096):
                batch = cache.features[start : start + 4096].astype(np.float64)
                sums += batch.sum(axis=0)
                squares += np.square(batch).sum(axis=0)
            n = len(cache.rows)
            variance = np.maximum(0, squares / n - (sums / n) ** 2)
            self.noise_std = (0.05 * np.sqrt(variance)).astype(np.float32)

    def __len__(self):
        return len(self.windows)

    def __getitem__(self, i):
        group, end, rows = self.windows[i]
        if self.train:
            stretched = WindowSpec(self.spec.T, self.spec.step_s * self.rng.uniform(0.8, 1.2))
            shifted = end + self.rng.uniform(-self.spec.step_s / 2, self.spec.step_s / 2)
            if group.times[0] - EPS <= shifted - stretched.span and shifted <= group.times[-1]:
                indices = stretched.indices(group.times, shifted)
                if indices is not None:
                    rows = group.rows[indices]
        features = self.cache.features[rows].astype(np.float32)
        if self.train:
            features += self.rng.standard_normal(features.shape, dtype=np.float32) * self.noise_std
            features *= self.rng.random(FEATURE_DIM) >= 0.1
        return torch.from_numpy(features), group.label


def train_temporal(
    config_path: Path, *, resume: Path | None = None, device: str | None = None
) -> Path:
    config = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    root = config_path.parent / config["features_root"]
    train_root = config_path.parent / config.get("train_features_root", config["features_root"])
    out = (config_path.parent / config["out_dir"]).resolve()
    spec = WindowSpec(config["T"], config["step_s"])
    if min(config["epochs"], config["patience"], config["batch_size"]) < 1:
        raise ValueError("Expected positive epochs, patience and batch_size")
    train_cache = FeatureCache(train_root / "frames_train")
    val_cache = FeatureCache(root / "frames_val")
    frame_sha = val_cache.metadata["frame_checkpoint_sha256"]
    oof_folds = train_cache.metadata.get("oof_folds")
    if not oof_folds and train_cache.metadata["frame_checkpoint_sha256"] != frame_sha:
        raise ValueError("Train and validation features came from different frame checkpoints")
    train = SequenceDataset(train_cache, spec, config["stride_s"], train=True)
    val = SequenceDataset(val_cache, spec, config["stride_s"])
    batch_size, seed = config["batch_size"], config["seed"]
    device = torch.device(device) if device else select_device()
    torch.manual_seed(seed)
    model = TemporalHead().to(device)
    optimizer = torch.optim.AdamW(
        model.parameters(), lr=config["lr"], weight_decay=config["weight_decay"]
    )
    counts = np.bincount(train.labels, minlength=len(CLASSES))
    generator = torch.Generator()
    sampler = WeightedRandomSampler(1 / counts[train.labels], len(train), generator=generator)
    train_loader = DataLoader(train, batch_size=batch_size, sampler=sampler)
    val_loader = DataLoader(val, batch_size=batch_size)
    metadata = {
        "frame_checkpoint_sha256": frame_sha,
        "T": spec.T,
        "step_s": spec.step_s,
        "feature_dim": FEATURE_DIM,
        "classes": list(CLASSES),
    }
    if oof_folds:
        metadata["oof_folds"] = oof_folds
    history = []
    best = -1.0
    best_epoch = 0
    best_model = None
    start = 1
    run_config = {k: v for k, v in config.items() if k not in {"epochs", "out_dir"}}
    if resume is not None:
        state = torch.load(resume, map_location="cpu", weights_only=True)
        if state["metadata"] != metadata or state["config"] != run_config:
            raise ValueError("Resume checkpoint is incompatible with config or frame features")
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        start = state["epoch"] + 1
        history = state["history"]
        best, best_epoch, best_model = state["best"], state["best_epoch"], state["best_model"]
    if resume is None and any((out / name).exists() for name in ("last.pt", "best.pt")):
        raise FileExistsError(f"{out}: supply --resume or choose a new output directory")
    out.mkdir(parents=True, exist_ok=True)
    write_json(out / "metadata.json", metadata)
    if history:
        _write_history(out, history)
    if best_model is not None:
        _save_checkpoint(out / "best.pt", {"model": best_model, "metadata": metadata})
    for epoch in range(start, config["epochs"] + 1):
        if best_epoch and epoch - best_epoch > config["patience"]:
            break
        generator.manual_seed(seed + epoch)
        torch.manual_seed(seed + epoch)
        train.rng = np.random.default_rng([seed, epoch])
        model.train()
        total_loss = torch.zeros((), device=device)
        for features, labels in train_loader:
            optimizer.zero_grad(set_to_none=True)
            loss = nn.functional.cross_entropy(model(features.to(device)), labels.to(device))
            loss.backward()
            optimizer.step()
            total_loss += loss.detach() * len(labels)
        val_loss, metrics = _validate(model, val_loader, device, amp=False)
        score = metrics["macro_f1"]
        history.append(
            {
                "epoch": epoch,
                "train_loss": total_loss.item() / len(train),
                "val_loss": val_loss,
                "val_macro_f1": score,
            }
        )
        if score > best:
            best, best_epoch = score, epoch
            best_model = {
                name: value.detach().cpu().clone() for name, value in model.state_dict().items()
            }
        _save_checkpoint(
            out / "last.pt",
            {
                "model": model.state_dict(),
                "optimizer": optimizer.state_dict(),
                "epoch": epoch,
                "metadata": metadata,
                "config": run_config,
                "history": history,
                "best": best,
                "best_epoch": best_epoch,
                "best_model": best_model,
            },
        )
        if best_epoch == epoch:
            _save_checkpoint(out / "best.pt", {"model": best_model, "metadata": metadata})
        _write_history(out, history)
        print(f"Epoch {epoch}: val macro-F1 {score:.4f}")
    return out
