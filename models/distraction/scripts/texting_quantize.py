"""Quantize only convolution layers of the offline Drive&Act locator. No runtime changes."""

import argparse
import hashlib
import json
from collections import Counter
from pathlib import Path

import cv2
import numpy as np
import onnx
import onnxruntime as ort
from onnxruntime.quantization import CalibrationDataReader, quantize_static
from texting_mirror_replay import evidence
from texting_pilot import checked, load, measure


class TrainingReader(CalibrationDataReader):
    def __init__(self, tensor):
        self.source = iter(tensor.cpu().numpy())

    def get_next(self):
        x = next(self.source, None)
        return None if x is None else {"grey": x[None]}


def infer(model, x):
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(model), opts, providers=["CPUExecutionProvider"])
    maps = np.concatenate([session.run(None, {"grey": im[None]})[0] for im in x])
    if not np.isfinite(maps).all():
        raise ValueError("nonfinite outputs")
    return 1 / (1 + np.exp(-maps.clip(-60, 60)))


def run(root):
    cv2.setNumThreads(1)
    folder = root / "pilot-roi"
    src, dst = folder / "locator.onnx", folder / "locator-int8.onnx"
    if (
        hashlib.sha256(src.read_bytes()).hexdigest()
        != json.loads((folder / "calibrated.json").read_text())["export"]["sha256"]
    ):
        raise ValueError("source model changed")
    rows = checked(root)
    train, _, _ = load(root, rows, "train")
    quantize_static(
        src, dst, TrainingReader(train), per_channel=True, op_types_to_quantize=["Conv"]
    )
    onnx.checker.check_model(str(dst))
    counts = Counter(n.op_type for n in onnx.load(dst).graph.node)
    if counts["QuantizeLinear"] == 0:
        raise ValueError("no quantized layers")
    val, _, marks = load(root, rows, "val")
    a, b = [infer(path, val.cpu().numpy()) for path in (src, dst)]
    delta = np.abs(np.array(list(map(evidence, a))) - np.array(list(map(evidence, b))))
    report = dict(
        fp32=measure(a, marks),
        quantized=measure(b, marks),
        max_evidence_change=float(delta.max()),
        mean_evidence_change=float(delta.mean()),
        quantize_nodes=counts["QuantizeLinear"],
        fp32_bytes=src.stat().st_size,
        quantized_bytes=dst.stat().st_size,
        sha256=hashlib.sha256(dst.read_bytes()).hexdigest(),
    )
    print(report)
    (folder / "quantized.json").write_text(json.dumps(report, indent=2))


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    run(p.parse_args().root)
