import csv
import json
from pathlib import Path

import cv2
import numpy as np
import onnx
import pytest
from onnxruntime.quantization import CalibrationMethod

from rtdms_eating import CLASSES
from rtdms_eating.inference.predictor import OnnxPredictor, read_sidecar
from rtdms_eating.models import quantize
from rtdms_eating.models.quantize import quantize_model


def _manifest(root: Path, split: str, count: int, *, row_split: str | None = None) -> None:
    rng = np.random.default_rng(42 if split == "train" else 43)
    with (root / f"frames_{split}.csv").open("w", newline="", encoding="utf-8") as stream:
        writer = csv.writer(stream)
        writer.writerow(["path", "label", "split"])
        for i in range(count):
            name = f"{split}_{i}.png"
            crop = rng.integers(0, 256, (224, 224), dtype=np.uint8)
            assert cv2.imwrite(str(root / name), crop)
            writer.writerow([name, CLASSES[i % len(CLASSES)], row_split or split])


def test_static_quantization(tmp_path: Path, exported_model: Path) -> None:
    _manifest(tmp_path, "train", 18)
    external = tmp_path / "external"
    external.mkdir()
    _manifest(external, "val", 6)
    out = tmp_path / "eating_int8.onnx"
    report = quantize_model(
        exported_model,
        out,
        tmp_path,
        manifest=external / "frames_val.csv",
        samples=16,
        limit=5,
        threads=1,
    )
    assert any(node.op_type == "QuantizeLinear" for node in onnx.load(out).graph.node)
    predictor = OnnxPredictor(out, threads=1)
    probs, _ = predictor.predict(np.zeros((3, 224, 224), dtype=np.float32))
    assert probs.shape == (3,)
    np.testing.assert_allclose(probs.sum(), 1, atol=1e-6)
    assert read_sidecar(out)["quantization"] == report["calibration"]
    assert report["calibration"]["samples"] == 16
    assert sorted(report["calibration"]["per_class"].values()) == [5, 5, 6]
    assert report["frames"] == 5
    assert 0 <= report["argmax_agreement_pct"] <= 100
    assert 0 <= report["mean_abs_probability_delta"] <= 1
    for key in ("fp32", "int8"):
        assert 0 <= report[key]["accuracy"] <= 1
        assert 0 <= report[key]["macro_f1"] <= 1
        assert set(report[key]["per_class"]) == set(CLASSES)
        assert all("recall" in score for score in report[key]["per_class"].values())
    assert json.loads((tmp_path / "quant_report.json").read_text(encoding="utf-8")) == report
    assert "DRINKING recall" in (tmp_path / "quant_report.md").read_text(encoding="utf-8")


def test_calibration_rejects_non_train_rows(tmp_path: Path, exported_model: Path) -> None:
    _manifest(tmp_path, "train", 1, row_split="val")
    with pytest.raises(ValueError, match="calibration requires train rows"):
        quantize_model(exported_model, tmp_path / "int8.onnx", tmp_path, threads=1)


@pytest.mark.parametrize("method", [CalibrationMethod.MinMax, CalibrationMethod.Entropy])
def test_calibration_method_reaches_quantize_static(
    tmp_path: Path, exported_model: Path, monkeypatch: pytest.MonkeyPatch, method: CalibrationMethod
) -> None:
    _manifest(tmp_path, "train", 1)
    _manifest(tmp_path, "val", 1)
    out = tmp_path / "int8.onnx"

    def check_method(prepared, staged, reader, **kwargs):
        assert kwargs["calibrate_method"] is method
        assert staged != out and not staged.exists()
        raise RuntimeError("calibration method verified")

    monkeypatch.setattr(quantize, "quant_pre_process", lambda *_: None)
    monkeypatch.setattr(quantize, "quantize_static", check_method)
    with pytest.raises(RuntimeError, match="calibration method verified"):
        quantize_model(exported_model, out, tmp_path, method=method, threads=1)
