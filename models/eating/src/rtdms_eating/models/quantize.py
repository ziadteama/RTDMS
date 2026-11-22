"""Calibrate static QDQ INT8 on training crops and compare held-out predictions."""

import csv
import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
from onnxruntime.quantization import (
    CalibrationDataReader,
    CalibrationMethod,
    QuantFormat,
    QuantType,
    quantize_static,
)
from onnxruntime.quantization.shape_inference import quant_pre_process

from rtdms_eating import CLASSES
from rtdms_eating.datasets.manifests import crop_path
from rtdms_eating.datasets.preprocessing import normalize
from rtdms_eating.inference.predictor import INPUT_NAME, OnnxPredictor
from rtdms_eating.training.metrics import classification_metrics

Crop = tuple[Path, str]


def _read_crops(manifest: Path, root: Path | None = None, *, train: bool = False) -> list[Crop]:
    root = root if root is not None else manifest.parent
    with manifest.open(newline="", encoding="utf-8-sig") as stream:
        reader = csv.DictReader(stream)
        required = {"path", "label", "split"} if train else {"path", "label"}
        if not required.issubset(reader.fieldnames or ()):
            raise ValueError(f"{manifest}: expected columns {sorted(required)}")
        rows = []
        for row in reader:
            if train and row["split"] != "train":
                raise ValueError(f"{manifest}:{reader.line_num}: calibration requires train rows")
            if row["label"] not in CLASSES or not row["path"]:
                raise ValueError(f"{manifest}:{reader.line_num}: expected a labelled crop path")
            rows.append((crop_path(row, root), row["label"]))
    if not rows:
        raise ValueError(f"{manifest}: no labelled crops")
    return rows


def _stratified(rows: list[Crop], count: int, seed: int) -> list[Crop]:
    # Draw in class rounds. Small classes exhaust without duplication.
    rng = np.random.default_rng(seed)
    groups = [
        iter(rng.permutation([i for i, row in enumerate(rows) if row[1] == c])) for c in CLASSES
    ]
    selected = []
    while len(selected) < min(count, len(rows)):
        for group in rng.permutation(len(groups)):
            index = next(groups[group], None)
            if index is not None:
                selected.append(rows[index])
                if len(selected) == count:
                    break
    return selected


def _tensor(path: Path, metadata: dict) -> np.ndarray:
    image = cv2.imread(str(path), cv2.IMREAD_GRAYSCALE)
    size = metadata["input_size"]
    if image is None or image.shape != (size, size):
        raise ValueError(f"{path}: expected a readable {size}x{size} grayscale crop")
    return normalize(image, tuple(metadata["mean"]), tuple(metadata["std"]))


class CropCalibrationReader(CalibrationDataReader):
    def __init__(self, rows: list[Crop], metadata: dict) -> None:
        self.rows = rows
        self.metadata = metadata
        self.rewind()

    def rewind(self) -> None:
        self.remaining = iter(self.rows)

    def get_next(self) -> dict[str, np.ndarray] | None:
        row = next(self.remaining, None)
        return None if row is None else {INPUT_NAME: _tensor(row[0], self.metadata)[None]}


def quantize_model(
    model: Path,
    out: Path,
    data_root: Path,
    *,
    manifest: Path | None = None,
    root: Path | None = None,
    samples: int = 300,
    seed: int = 42,
    method: CalibrationMethod = CalibrationMethod.MinMax,
    limit: int | None = None,
    threads: int = 3,
) -> dict:
    if samples < 1 or (limit is not None and limit < 1):
        raise ValueError("Sample count and evaluation limit must be positive")
    if out.suffix != ".onnx" or out.resolve() == model.resolve():
        raise ValueError("Expected a distinct .onnx output path")

    fp32 = OnnxPredictor(model, threads)
    metadata = fp32.metadata
    if metadata is None or "quantization" in metadata:
        raise ValueError(f"{model}: expected a verified FP32 export with its JSON sidecar")
    train = data_root / "frames_train.csv"
    evaluation = manifest if manifest is not None else data_root / "frames_val.csv"
    if evaluation.resolve() == train.resolve():
        raise ValueError("Evaluation must use a separate labelled manifest")
    calibration = _stratified(_read_crops(train, train=True), samples, seed)
    rows = _read_crops(evaluation, root)[:limit]
    calibration_info = {
        "format": "QDQ",
        "weight_type": "QInt8",
        "activation_type": "QInt8",
        "per_channel_weights": True,
        "method": method.name,
        "manifest": str(train.resolve()),
        "seed": seed,
        "samples": len(calibration),
        "per_class": dict(Counter(label for _, label in calibration)),
        "source_model": str(model.resolve()),
        "source_fp32_parity": metadata["parity"],
    }
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        prepared = Path(directory) / "prepared.onnx"
        staged = Path(directory) / "quantized.onnx"
        quant_pre_process(model, prepared)
        quantize_static(
            prepared,
            staged,
            CropCalibrationReader(calibration, metadata),
            quant_format=QuantFormat.QDQ,
            per_channel=True,
            activation_type=QuantType.QInt8,
            weight_type=QuantType.QInt8,
            calibrate_method=method,
        )
        sidecar = staged.with_suffix(".json")
        quantized_metadata = {key: value for key, value in metadata.items() if key != "parity"}
        quantized_metadata["quantization"] = calibration_info
        sidecar.write_text(
            json.dumps(quantized_metadata, indent=2) + "\n",
            encoding="utf-8",
        )
        int8 = OnnxPredictor(staged, threads)
        truth, fp_preds, int_preds = [], [], []
        total_delta = 0.0
        for path, label in rows:
            tensor = _tensor(path, metadata)
            before, _ = fp32.predict(tensor)
            after, _ = int8.predict(tensor)
            truth.append(CLASSES.index(label))
            fp_preds.append(int(before.argmax()))
            int_preds.append(int(after.argmax()))
            total_delta += float(np.abs(before - after).mean())
        del int8
        report = {
            "calibration": calibration_info,
            "evaluation_manifest": str(evaluation.resolve()),
            "frames": len(rows),
            "fp32": classification_metrics(np.asarray(truth), np.asarray(fp_preds)),
            "int8": classification_metrics(np.asarray(truth), np.asarray(int_preds)),
            "argmax_agreement_pct": 100.0 * float(np.mean(np.equal(fp_preds, int_preds))),
            "mean_abs_probability_delta": total_delta / len(rows),
        }
        staged.replace(out)
        sidecar.replace(out.with_suffix(".json"))
    _write_report(out.parent, report)
    return report


def _write_report(directory: Path, report: dict) -> None:
    (directory / "quant_report.json").write_text(
        json.dumps(report, indent=2, allow_nan=False) + "\n", encoding="utf-8"
    )
    calibration = report["calibration"]
    lines = [
        "# Static INT8 evaluation",
        "",
        f"- Calibration: {calibration['samples']} train crops, {calibration['method']}",
        f"- Evaluation: {report['frames']} labelled crops from {report['evaluation_manifest']}",
        f"- Argmax agreement: {report['argmax_agreement_pct']:.2f}%",
        f"- Mean absolute probability delta: {report['mean_abs_probability_delta']:.6f}",
        "",
        "| Metric | FP32 | INT8 |",
        "| --- | ---: | ---: |",
    ]
    fp32, int8 = report["fp32"], report["int8"]
    for name, key in (("Accuracy", "accuracy"), ("Macro-F1", "macro_f1")):
        lines.append(f"| {name} | {fp32[key]:.4f} | {int8[key]:.4f} |")
    for name in CLASSES:
        recall = [scores["per_class"][name] for scores in (fp32, int8)]
        values = [f"{r['recall']:.4f}" if r["recall_defined"] else "n/a" for r in recall]
        lines.append(f"| {name} recall | {' | '.join(values)} |")
    (directory / "quant_report.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
