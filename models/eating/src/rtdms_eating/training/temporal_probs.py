"""Produce event scorer probability dumps from a whole-video feature cache."""

import csv
from collections import defaultdict
from pathlib import Path

import numpy as np
import torch

from rtdms_eating import CLASSES
from rtdms_eating.datasets.prepare_data import FRAME_FIELDS
from rtdms_eating.models.temporal_model import TemporalHead
from rtdms_eating.training.evaluate import DUMP_FIELDS, PROB_FIELDS
from rtdms_eating.training.features import FeatureCache
from rtdms_eating.training.train import select_device
from rtdms_eating.windows import FEATURE_DIM, WindowSpec, softmax


@torch.inference_mode()
def dump_temporal_probs(
    cache_path: Path,
    out: Path,
    checkpoint: Path | None = None,
    *,
    fuse: str = "temporal",
    batch_size: int = 128,
    device: str | None = None,
) -> Path:
    if fuse not in {"temporal", "mean", "frame"} or batch_size < 1:
        raise ValueError("Expected a valid fusion mode and positive batch size")
    cache = FeatureCache(cache_path)
    probs = np.full((len(cache.rows), len(CLASSES)), np.nan, dtype=np.float32)
    if fuse != "temporal":
        logits = np.load(cache_path / "logits.npy", mmap_mode="r")
        if logits.shape != probs.shape or not np.isfinite(logits).all():
            raise ValueError("Invalid cached frame logits")
        frame_probs = softmax(logits)
    if fuse == "frame":
        probs = frame_probs
    else:
        if checkpoint is None:
            raise ValueError("Temporal scoring requires a checkpoint")
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        meta = state["metadata"]
        if (
            meta["frame_checkpoint_sha256"] != cache.metadata["frame_checkpoint_sha256"]
            or meta["feature_dim"] != FEATURE_DIM
            or tuple(meta["classes"]) != CLASSES
        ):
            raise ValueError("Temporal checkpoint is incompatible with the feature cache")
        spec = WindowSpec(meta["T"], meta["step_s"])
        device = torch.device(device) if device else select_device()
        model = TemporalHead()
        model.load_state_dict(state["model"])
        model.to(device).eval()
        groups = defaultdict(list)
        for i, row in enumerate(cache.rows):
            key = tuple(row[name] for name in ("split", "driver", "video"))
            groups[key].append((float(row["t_s"]), i))
        for samples in groups.values():
            times, rows = map(np.asarray, zip(*sorted(samples), strict=True))
            if not np.isfinite(times).all() or np.any(np.diff(times) <= 0):
                raise ValueError("Expected finite, unique timestamps per stream")
            for start in range(0, len(rows), batch_size):
                windows, output_rows = [], []
                for i in range(start, min(start + batch_size, len(rows))):
                    indices = spec.indices(times[: i + 1], times[i])
                    if indices is not None:
                        windows.append(rows[indices])
                        output_rows.append(rows[i])
                if windows:
                    features = cache.features[np.stack(windows)].astype(np.float32)
                    scores = model(torch.from_numpy(features).to(device)).softmax(dim=1).cpu()
                    probs[output_rows] = scores.numpy()
        if fuse == "mean":
            probs = (probs + frame_probs) * 0.5

    out.parent.mkdir(parents=True, exist_ok=True)
    temp = out.with_suffix(".tmp")
    with temp.open("w", newline="", encoding="utf-8") as stream:
        writer = csv.DictWriter(stream, fieldnames=DUMP_FIELDS)
        writer.writeheader()
        for frame, vector in zip(cache.rows, probs, strict=True):
            row = {key: frame.get(key, "") for key in FRAME_FIELDS}
            if np.isfinite(vector).all():
                row.update(zip(PROB_FIELDS, map(float, vector), strict=True))
            writer.writerow(row)
    temp.replace(out)
    return out
