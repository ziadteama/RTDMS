import json
import shutil
from pathlib import Path

import numpy as np
import pytest

from rtdms_eating import CLASSES
from rtdms_eating.inference.predictor import OnnxPredictor, read_sidecar
from rtdms_eating.models.export import export_model


def test_probability_batch_and_session_options(exported_model: Path) -> None:
    predictor = OnnxPredictor(exported_model, threads=2, inter_op=1)
    options = predictor.session.get_session_options()
    assert options.intra_op_num_threads == 2
    assert options.inter_op_num_threads == 1
    assert predictor.classes == CLASSES
    image = np.zeros((3, 224, 224), dtype=np.float32)
    single, elapsed = predictor.predict(image)
    batch, batch_elapsed = predictor.predict_batch(np.stack([image, image]))
    assert single.shape == (3,)
    assert batch.shape == (2, 3)
    assert batch.dtype == single.dtype == np.float32
    assert elapsed > 0 and batch_elapsed > 0
    np.testing.assert_allclose(batch.sum(axis=1), 1, atol=1e-6)
    np.testing.assert_allclose(batch, np.stack([single, single]), atol=1e-6)


def test_dynamic_batch(tmp_path: Path, export_checkpoint: Path) -> None:
    path = tmp_path / "dynamic.onnx"
    export_model(export_checkpoint, path, samples=2, dynamic_batch=True)
    predictor = OnnxPredictor(path, threads=1)
    assert predictor.dynamic_batch
    batch, _ = predictor.predict_batch(np.zeros((2, 3, 224, 224), dtype=np.float32))
    assert batch.shape == (2, 3)
    np.testing.assert_allclose(batch.sum(axis=1), 1, atol=1e-6)


@pytest.mark.parametrize(
    ("change", "error"),
    [
        ({"classes": list(reversed(CLASSES))}, "unexpected class order"),
        ({"input_shape": [None, 3, 224, 224]}, "sidecar input name or shape"),
        ({"input_name": "image"}, "sidecar input name or shape"),
    ],
)
def test_reject_bad_sidecar(tmp_path: Path, exported_model: Path, change: dict, error: str) -> None:
    model = tmp_path / "eating.onnx"
    shutil.copyfile(exported_model, model)
    model.with_suffix(".json").write_text(
        json.dumps({**read_sidecar(exported_model), **change}), encoding="utf-8"
    )
    with pytest.raises(ValueError, match=error):
        OnnxPredictor(model, threads=1)


def test_missing_model(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="ONNX model file not found"):
        OnnxPredictor(tmp_path / "missing.onnx", threads=1)
