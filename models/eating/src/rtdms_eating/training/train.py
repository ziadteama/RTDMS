"""Train and checkpoint the baseline frame classifier."""

import csv
import hashlib
import json
import logging
import math
import os
import random
import subprocess
from collections import Counter
from collections.abc import Mapping, Sequence
from dataclasses import asdict
from datetime import UTC, datetime
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import torch
import torchvision
import yaml
from torch import nn
from torch.utils.data import DataLoader, Dataset, RandomSampler, Sampler, WeightedRandomSampler

from rtdms_eating import CLASSES
from rtdms_eating.config import TrainConfig
from rtdms_eating.datasets.dataset import LABEL_IDS, ManifestDataset
from rtdms_eating.logging_utils import setup_logging
from rtdms_eating.models.mobilenet import build_model
from rtdms_eating.training.metrics import classification_metrics


def source_class_weights(
    rows: Sequence[dict[str, str]],
    multipliers: Mapping[str, float],
) -> list[float]:
    """Give each observed source/class cell the total weight of its source multiplier."""
    cells = [(row.get("source"), row["label"]) for row in rows]
    if any(not source for source, _ in cells):
        raise ValueError("source_class_balanced requires a source on every training row")
    counts = Counter(cells)
    return [multipliers.get(source or "", 1.0) / counts[source, label] for source, label in cells]


def now() -> str:
    return datetime.now(UTC).isoformat()


def write_json(path: Path, value: dict) -> None:
    path.write_text(json.dumps(value, indent=2, allow_nan=False) + "\n", encoding="utf-8")


def _save_checkpoint(path: Path, state: dict) -> None:
    temp = path.with_suffix(".tmp")
    torch.save(state, temp)
    temp.replace(path)


def select_device() -> torch.device:
    return torch.device("cuda" if torch.cuda.is_available() else "cpu")


def _worker_init(_: int) -> None:
    cv2.setNumThreads(1)


def frame_loader(
    dataset: Dataset,
    batch_size: int,
    workers: int,
    device: torch.device,
    *,
    generator: torch.Generator | None = None,
    sampler: Sampler[int] | None = None,
) -> DataLoader:
    return DataLoader(
        dataset,
        batch_size=batch_size,
        num_workers=workers,
        persistent_workers=workers > 0,
        pin_memory=device.type == "cuda",
        generator=generator,
        sampler=sampler,
        worker_init_fn=_worker_init,
    )


def _rng_state(device: torch.device) -> dict:
    name, keys, position, has_gauss, gaussian = np.random.get_state()
    return {
        "python": random.getstate(),
        "numpy": (name, keys.tolist(), position, has_gauss, gaussian),
        "torch": torch.get_rng_state(),
        "cuda": torch.cuda.get_rng_state_all() if device.type == "cuda" else None,
    }


def _restore_rng(state: dict, device: torch.device) -> None:
    random.setstate(state["python"])
    name, keys, position, has_gauss, gaussian = state["numpy"]
    np.random.set_state((name, np.asarray(keys, dtype=np.uint32), position, has_gauss, gaussian))
    torch.set_rng_state(state["torch"])
    if device.type == "cuda" and state["cuda"] is not None:
        torch.cuda.set_rng_state_all(state["cuda"])


def _metadata(
    cfg: TrainConfig, device: torch.device, train: ManifestDataset, val: ManifestDataset
) -> dict:
    try:
        commit = subprocess.check_output(
            ["git", "rev-parse", "HEAD"],
            cwd=Path(__file__).resolve().parent,
            stderr=subprocess.DEVNULL,
            text=True,
            timeout=5,
        ).strip()
    except (OSError, subprocess.SubprocessError):
        commit = None
    class_counts = {
        split: {name: int(np.count_nonzero(ds.labels == i)) for name, i in LABEL_IDS.items()}
        for split, ds in (("train", train), ("val", val))
    }
    manifests = {}
    for key, path in cfg.data.manifests.items():
        if not path.is_file():
            continue
        with path.open("rb") as stream:
            digest = hashlib.file_digest(stream, "sha256").hexdigest()
        manifests[key] = {"path": str(path), "sha256": digest}
        if key.startswith("streams_"):
            counts = dict.fromkeys((*CLASSES, "UNLABELLED"), 0)
            with path.open(newline="", encoding="utf-8-sig") as stream:
                for row in csv.DictReader(stream):
                    label = row["label"]
                    counts[label] = counts.get(label, 0) + 1
            class_counts[key] = counts
    return {
        "git_commit": commit,
        "torch": str(torch.__version__),
        "torchvision": str(torchvision.__version__),
        "cuda": torch.version.cuda,
        "device": str(device),
        "gpu": torch.cuda.get_device_name(device) if device.type == "cuda" else None,
        "manifests": manifests,
        "class_counts": class_counts,
        "start_time": now(),
        "end_time": None,
        "best_epoch": None,
    }


def _write_history(out: Path, history: list[dict]) -> None:
    with (out / "history.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=list(history[0]))
        writer.writeheader()
        writer.writerows(history)


def _plot(out: Path, history: list[dict], best: dict, best_epoch: int) -> None:
    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        logging.getLogger("rtdms_eating").warning(
            "Matplotlib unavailable. See history.csv and confusion_matrix.json."
        )
        return
    epochs = [row["epoch"] for row in history]
    fig, (loss, score) = plt.subplots(1, 2, figsize=(9, 4), layout="constrained")
    for key in ("train_loss", "val_loss"):
        loss.plot(epochs, [row[key] for row in history], label=key)
    loss.legend()
    loss.set(xlabel="Epoch", ylabel="Loss")
    score.plot(epochs, [row["val_macro_f1"] for row in history])
    score.set(xlabel="Epoch", ylabel="Validation macro-F1", ylim=(0, 1))
    fig.savefig(out / "curves.png", dpi=150)
    plt.close(fig)
    fig, ax = plt.subplots(layout="constrained")
    matrix = np.asarray(best["confusion_matrix"])
    heatmap = ax.imshow(matrix, cmap="Blues")
    for (row, col), count in np.ndenumerate(matrix):
        ax.text(
            col,
            row,
            str(count),
            ha="center",
            va="center",
            color="white" if count > matrix.max() / 2 else "black",
        )
    ax.set(
        xticks=range(len(CLASSES)),
        xticklabels=CLASSES,
        yticks=range(len(CLASSES)),
        yticklabels=CLASSES,
        xlabel="Predicted",
        ylabel="True",
        title=f"Epoch {best_epoch}",
    )
    fig.colorbar(heatmap, ax=ax)
    fig.savefig(out / "confusion_matrix.png", dpi=150)
    plt.close(fig)


@torch.inference_mode()
def _validate(
    model: nn.Module, loader: DataLoader, device: torch.device, amp: bool
) -> tuple[float, dict]:
    model.eval()
    loss = torch.zeros((), device=device)
    truths, predictions = [], []
    for images, labels in loader:
        images = images.to(device, non_blocking=True)
        targets = labels.to(device, non_blocking=True)
        with torch.amp.autocast(device.type, dtype=torch.float16, enabled=amp):
            logits = model(images)
            loss += nn.functional.cross_entropy(logits, targets, reduction="sum")
        truths.append(labels.numpy())
        predictions.append(logits.argmax(dim=1).cpu().numpy())
    report = classification_metrics(np.concatenate(truths), np.concatenate(predictions))
    return loss.item() / report["frames"], report


def main(
    config: TrainConfig,
    resume: str | Path | None = None,
    *,
    exclude_drivers: frozenset[str] = frozenset(),
) -> Path:
    cfg = config
    out = cfg.out_dir
    state = None
    if resume is not None:
        if Path(resume).resolve().parent != out.resolve():
            raise ValueError("--resume must point to a checkpoint in the run directory")
        state = torch.load(resume, map_location="cpu", weights_only=True)
    elif (out / "last.pt").exists() or (out / "best.pt").exists():
        raise ValueError(f"{out} already has checkpoints. Resume or choose a new run name.")
    out.mkdir(parents=True, exist_ok=True)
    log = setup_logging(log_file=out / "train.log")
    log.info("Excluded training drivers: %s", sorted(exclude_drivers))
    if cfg.deterministic:
        os.environ.setdefault("CUBLAS_WORKSPACE_CONFIG", ":4096:8")
    device = select_device()
    if device.type == "cpu":
        log.warning("CUDA unavailable. Training on CPU with AMP disabled.")
    else:
        log.info("Training on %s (%s)", device, torch.cuda.get_device_name(device))
    amp = cfg.amp and device.type == "cuda"
    random.seed(cfg.seed)
    np.random.seed(cfg.seed % 2**32)
    torch.manual_seed(cfg.seed)
    torch.use_deterministic_algorithms(cfg.deterministic)
    torch.backends.cudnn.benchmark = device.type == "cuda" and not cfg.deterministic
    cv2.setNumThreads(1)

    train, val = (
        ManifestDataset(
            cfg.data.manifests[split],
            cfg.data.out_root,
            train=split == "train",
            aug=cfg.augmentation,
            mean=cfg.mean,
            std=cfg.std,
            image_size=cfg.image_size,
            seed=cfg.seed,
            exclude_drivers=exclude_drivers,
        )
        for split in ("train", "val")
    )
    if not len(train) or not len(val):
        raise ValueError("Training and validation manifests must each contain labelled frames")
    counts = np.bincount(train.labels, minlength=len(CLASSES))
    train_rng, order_rng, val_rng = (torch.Generator().manual_seed(cfg.seed + i) for i in range(3))
    sampler: Sampler[int]
    if cfg.sampler == "class_balanced":
        sampler = WeightedRandomSampler(
            1 / counts[train.labels], len(train), replacement=True, generator=order_rng
        )
    elif cfg.sampler == "source_class_balanced":
        sampler = WeightedRandomSampler(
            source_class_weights(train.rows, cfg.source_weights),
            len(train),
            replacement=True,
            generator=order_rng,
        )
    else:
        # Keep shuffle order independent of worker initialization on resume.
        sampler = RandomSampler(train, generator=order_rng)
    train_loader = frame_loader(
        train,
        cfg.batch_size,
        cfg.num_workers,
        device,
        generator=train_rng,
        sampler=sampler,
    )
    val_loader = frame_loader(val, cfg.batch_size, cfg.num_workers, device, generator=val_rng)
    model = build_model(len(CLASSES), cfg.pretrained and state is None, cfg.dropout).to(device)
    optimizer = torch.optim.AdamW(model.parameters(), lr=cfg.lr, weight_decay=cfg.weight_decay)
    weights = None
    if cfg.class_weights == "inverse_sqrt":
        inverse = np.where(counts > 0, np.maximum(counts, 1) ** -0.5, 0)
        weights = torch.as_tensor(inverse, device=device, dtype=torch.float32)
    criterion = nn.CrossEntropyLoss(weight=weights, label_smoothing=cfg.label_smoothing)
    steps_per_epoch = len(train_loader)
    warmup = cfg.warmup_epochs * steps_per_epoch
    total = cfg.epochs * steps_per_epoch

    def lr_factor(step: int) -> float:
        if step < warmup:
            return (step + 1) / warmup
        progress = min(1.0, (step - warmup) / max(total - warmup, 1))
        return (1 + math.cos(math.pi * progress)) / 2

    scheduler = torch.optim.lr_scheduler.LambdaLR(optimizer, lr_factor)
    scaler = torch.amp.GradScaler("cuda", enabled=amp)
    metadata = _metadata(cfg, device, train, val)
    metadata["excluded_train_drivers"] = sorted(exclude_drivers)
    resolved = json.loads(json.dumps(asdict(cfg), default=str))
    history: list[dict] = []
    best_epoch, best_score, stale, first_epoch = 0, -1.0, 0, 1
    best: dict = {}
    if state is not None:
        previous = {"source_weights": {}, **state["config"]}
        mutable = {"epochs", "log_every", "pretrained", "early_stopping"}
        if any(resolved[key] != previous[key] for key in resolved.keys() - mutable):
            raise ValueError("Resume configuration differs from the checkpoint")
        if metadata["manifests"] != state["metadata"]["manifests"]:
            raise ValueError("Manifests have changed since the checkpoint")
        if metadata["excluded_train_drivers"] != state["metadata"].get(
            "excluded_train_drivers", []
        ):
            raise ValueError("Training driver exclusions differ from the checkpoint")
        if (out / "best.pt").exists() and Path(resume).name != "last.pt":
            raise ValueError("Resume from last.pt to continue the run's history")
        first_epoch = state["epoch"] + 1
        if first_epoch > cfg.epochs:
            raise ValueError(
                f"Checkpoint is at epoch {first_epoch - 1}. Increase epochs to continue."
            )
        model.load_state_dict(state["model"])
        optimizer.load_state_dict(state["optimizer"])
        scheduler.load_state_dict(state["scheduler"])
        # Keep the completed step count and recompute the cosine for a changed horizon.
        if cfg.epochs != previous["epochs"]:
            for base, group in zip(scheduler.base_lrs, optimizer.param_groups, strict=True):
                group["lr"] = base * lr_factor(scheduler.last_epoch)
        scaler.load_state_dict(state["scaler"] if amp and state["scaler"] else scaler.state_dict())
        _restore_rng(state["rng"], device)
        history = state["history"]
        best_epoch, best_score, stale, best = (
            state["best_epoch"],
            state["best_metric"],
            state["stale_epochs"],
            state["best_report"],
        )
        metadata.update(start_time=state["metadata"]["start_time"], best_epoch=best_epoch)
        log.info("Resuming at epoch %d from %s", first_epoch, resume)

    (out / "config.yaml").write_text(yaml.safe_dump(resolved, sort_keys=False), encoding="utf-8")
    write_json(out / "labels.json", LABEL_IDS)
    write_json(out / "metadata.json", metadata)
    for epoch in range(first_epoch, cfg.epochs + 1):
        started = perf_counter()
        order_rng.manual_seed(cfg.seed + epoch)
        train.epoch.fill_(epoch)
        model.train()
        loss_sum = torch.zeros((), device=device)
        seen = 0
        for step, (images, labels) in enumerate(train_loader, 1):
            images = images.to(device, non_blocking=True)
            labels = labels.to(device, non_blocking=True)
            optimizer.zero_grad(set_to_none=True)
            lr = optimizer.param_groups[0]["lr"]
            with torch.amp.autocast(device.type, dtype=torch.float16, enabled=amp):
                loss = criterion(model(images), labels)
            scaler.scale(loss).backward()
            scaler.step(optimizer)
            scaler.update()
            scheduler.step()
            loss_sum += loss.detach() * len(images)
            seen += len(images)
            if step % cfg.log_every == 0 or step == steps_per_epoch:
                log.info(
                    "Epoch %d step %d/%d train loss %.4f lr %.3g",
                    epoch,
                    step,
                    steps_per_epoch,
                    loss_sum.item() / seen,
                    lr,
                )

        val_loss, report = _validate(model, val_loader, device, amp)
        score = report["macro_f1"]
        log.info(
            "Epoch %d val loss %.4f accuracy %.4f macro-F1 %.4f",
            epoch,
            val_loss,
            report["accuracy"],
            score,
        )
        for name, metrics in report["per_class"].items():
            log.info(
                "  %s precision %.4f recall %.4f (support %d)",
                name,
                metrics["precision"],
                metrics["recall"],
                metrics["support"],
            )
        history.append(
            {
                "epoch": epoch,
                "train_loss": loss_sum.item() / seen,
                "val_loss": val_loss,
                "val_acc": report["accuracy"],
                "val_macro_f1": score,
                **{
                    f"recall_{name}": values["recall"]
                    for name, values in report["per_class"].items()
                },
                "lr": lr,
                "epoch_seconds": perf_counter() - started,
            }
        )
        improved = score > best_score
        if improved:
            best_epoch, best_score, stale, best = epoch, score, 0, report
        else:
            stale += 1
        metadata["best_epoch"] = best_epoch
        checkpoint = {
            "model": model.state_dict(),
            "optimizer": optimizer.state_dict(),
            "scaler": scaler.state_dict(),
            "scheduler": scheduler.state_dict(),
            "epoch": epoch,
            "best_epoch": best_epoch,
            "best_metric": best_score,
            "stale_epochs": stale,
            "best_report": best,
            "rng": _rng_state(device),
            "config": resolved,
            "labels": list(CLASSES),
            "history": history,
            "metadata": metadata,
        }
        if improved:
            _save_checkpoint(out / "best.pt", checkpoint)
            write_json(
                out / "confusion_matrix.json",
                {
                    "epoch": best_epoch,
                    "classes": list(CLASSES),
                    "matrix": best["confusion_matrix"],
                },
            )
        _save_checkpoint(out / "last.pt", checkpoint)
        _write_history(out, history)
        if stale >= cfg.early_stopping.patience:
            log.info("Early stopping after %d epochs without improvement", stale)
            break

    _plot(out, history, best, best_epoch)
    metadata["end_time"] = now()
    write_json(out / "metadata.json", metadata)
    return out
