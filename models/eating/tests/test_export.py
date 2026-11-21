import hashlib
import json
from pathlib import Path

import onnx

from rtdms_eating import CLASSES


def test_static_export(exported_model: Path, export_checkpoint: Path) -> None:
    onnx.checker.check_model(str(exported_model))
    graph = onnx.load(exported_model)
    assert graph.opset_import[0].version == 17
    assert not any(node.op_type == "Softmax" for node in graph.graph.node)
    metadata = json.loads(exported_model.with_suffix(".json").read_text(encoding="utf-8"))
    assert (
        metadata["source_checkpoint_sha256"]
        == hashlib.sha256(export_checkpoint.read_bytes()).hexdigest()
    )
    assert metadata["classes"] == list(CLASSES)
    assert metadata["input_name"] == "input"
    assert metadata["input_shape"] == [1, 3, 224, 224]
    assert metadata["input_size"] == 224
    assert metadata["output"] == "logits"
    assert metadata["opset"] == 17
    assert all(metadata[key] for key in ("mean", "std", "roi_expectations", "export_time_utc"))
    parity = metadata["parity"]
    assert parity["max_abs_logit_diff"] <= 1e-4
    assert parity["matching_argmax"] == parity["samples"] == 3
