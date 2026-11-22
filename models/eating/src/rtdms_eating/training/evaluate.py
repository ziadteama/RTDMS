"""Score labelled frames or export probabilities in manifest order."""

import csv
from collections.abc import Iterator, Sequence
from pathlib import Path

import numpy as np
import torch
from torch import nn

from rtdms_eating import CLASSES
from rtdms_eating.datasets.dataset import ManifestDataset
from rtdms_eating.datasets.prepare_data import FRAME_FIELDS
from rtdms_eating.logging_utils import setup_logging
from rtdms_eating.models.mobilenet import build_model
from rtdms_eating.training.metrics import classification_metrics, group_accuracy
from rtdms_eating.training.train import frame_loader, select_device, write_json

PROB_FIELDS = [f"p_{name}" for name in CLASSES]
DUMP_FRAME_FIELDS = [*FRAME_FIELDS, "root"]
DUMP_FIELDS = [*DUMP_FRAME_FIELDS, *PROB_FIELDS]


class _Predictor:
    def __init__(self, checkpoint: str | Path, out: Path) -> None:
        out.mkdir(parents=True, exist_ok=True)
        self.log = setup_logging(log_file=out / "evaluate.log")
        self.device = select_device()
        self.log.info("Inference device %s", self.device)
        state = torch.load(checkpoint, map_location="cpu", weights_only=True)
        if tuple(state["labels"]) != CLASSES:
            raise ValueError(f"{checkpoint}: unexpected class order")
        self.cfg = state["config"]
        self.model: nn.Module = build_model(
            len(CLASSES), pretrained=False, dropout=self.cfg["dropout"]
        )
        self.model.load_state_dict(state["model"])
        self.model.to(self.device).eval()

    def dataset(self, manifest: str | Path, root: str | Path | None) -> ManifestDataset:
        return ManifestDataset(
            manifest,
            root if root is not None else Path(manifest).parent,
            include_unlabelled=True,
            image_size=self.cfg["image_size"],
            mean=tuple(self.cfg["mean"]),
            std=tuple(self.cfg["std"]),
        )

    def batches(self, dataset: ManifestDataset) -> Iterator[np.ndarray]:
        loader = frame_loader(dataset, self.cfg["batch_size"], self.cfg["num_workers"], self.device)
        for images, _ in loader:
            with torch.inference_mode():
                logits = self.model(images.to(self.device, non_blocking=True))
                probs = logits.softmax(dim=1).cpu().numpy()
            yield probs


def evaluate(
    checkpoint: str | Path,
    manifest: str | Path,
    out: str | Path | None = None,
    *,
    root: str | Path | None = None,
) -> dict:
    out = Path(out) if out is not None else Path(checkpoint).parent / f"eval_{Path(manifest).stem}"
    predictor = _Predictor(checkpoint, out)
    dataset = predictor.dataset(manifest, root)
    labelled = dataset.labels >= 0
    if not labelled.any():
        raise ValueError(f"{manifest}: no labelled frames to score")
    predicted = np.concatenate([probs.argmax(axis=1) for probs in predictor.batches(dataset)])
    truth, pred = dataset.labels[labelled], predicted[labelled]
    report = classification_metrics(truth, pred)
    report["unlabelled_frames"] = int((~labelled).sum())
    for group in ("driver", "modality"):
        values = np.asarray([row.get(group) or "(missing)" for row in dataset.rows])
        report[f"per_{group}"] = group_accuracy(truth, pred, values[labelled])
    write_json(out / "metrics.json", report)
    lines = [
        "# Frame classification metrics",
        "",
        f"- Labelled frames: {report['frames']}",
        f"- Unlabelled frames excluded: {report['unlabelled_frames']}",
        f"- Accuracy: {report['accuracy']:.4f}",
        f"- Macro-F1: {report['macro_f1']:.4f}",
        "",
        "## Per class",
        "",
        "| Class | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for name, values in report["per_class"].items():
        lines.append(
            f"| {name} | {values['precision']:.4f} | {values['recall']:.4f} | "
            f"{values['f1']:.4f} | {values['support']} |"
        )
    lines += [
        "",
        "Undefined precision and recall are reported as zero.",
        "",
        "## Confusion matrix",
        "",
        "| True / predicted | " + " | ".join(CLASSES) + " |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, row in zip(CLASSES, report["confusion_matrix"], strict=True):
        lines.append(f"| {name} | " + " | ".join(map(str, row)) + " |")
    for group in ("driver", "modality"):
        lines += [
            "",
            f"## Per {group}",
            "",
            "| Group | Accuracy | Frames |",
            "| --- | ---: | ---: |",
        ]
        for name, values in report[f"per_{group}"].items():
            safe_name = name.replace("|", "\\|")
            lines.append(f"| {safe_name} | {values['accuracy']:.4f} | {values['frames']} |")
    (out / "metrics.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    predictor.log.info("Wrote %s (%d labelled frames)", out / "metrics.json", len(truth))
    return report


def dump_probs(
    checkpoint: str | Path,
    manifests: str | Path | Sequence[str | Path],
    out: str | Path | None = None,
    *,
    root: str | Path | None = None,
) -> list[Path]:
    paths = [Path(manifests)] if isinstance(manifests, (str, Path)) else list(map(Path, manifests))
    if not paths or len({path.stem.casefold() for path in paths}) != len(paths):
        raise ValueError("Supply one or more manifests with unique filenames")
    default = f"eval_{paths[0].stem}" if len(paths) == 1 else "eval_streams"
    out = Path(out) if out is not None else Path(checkpoint).parent / default
    predictor = _Predictor(checkpoint, out)
    outputs = []
    for manifest in paths:
        dataset = predictor.dataset(manifest, root)
        output = out / ("probs.csv" if len(paths) == 1 else f"{manifest.stem}_probs.csv")
        temp = output.with_suffix(".tmp")
        rows = iter(dataset.rows)
        with temp.open("w", newline="", encoding="utf-8") as stream:
            writer = csv.DictWriter(stream, fieldnames=DUMP_FIELDS)
            writer.writeheader()
            for probs in predictor.batches(dataset):
                for vector in probs:
                    frame = next(rows)
                    row = {key: frame.get(key, "") for key in DUMP_FRAME_FIELDS}
                    row.update(zip(PROB_FIELDS, map(float, vector), strict=True))
                    writer.writerow(row)
        temp.replace(output)
        predictor.log.info("Wrote %s (%d frames)", output, len(dataset))
        outputs.append(output)
    return outputs
