"""Laptop only. Export and compare the FP32 control with ONNX Runtime on synthetic inputs."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from texting_control import model


def export(folder):
    torch.set_num_threads(1)
    net = model()
    ck = folder / "checkpoint.pt"
    state = torch.load(ck, weights_only=True, map_location="cpu")
    net.load_state_dict(state["network"])
    net.eval()
    torch.manual_seed(120)
    demo = torch.rand(1, 1, 72, 256) * 2 - 1
    paths = [folder / "control.onnx"]
    torch.onnx.export(
        net,
        demo,
        paths[0],
        dynamo=False,
        input_names=["grey"],
        output_names=["logits"],
        opset_version=17,
    )
    config = ort.SessionOptions()
    config.intra_op_num_threads = 1
    config.inter_op_num_threads = 1
    config.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    native = ort.InferenceSession(str(paths[0]), config, providers=["CPUExecutionProvider"])
    errors = []
    probes = [demo, torch.zeros_like(demo), -torch.ones_like(demo), torch.ones_like(demo)]
    for f in sorted((folder.parent / "val").glob("*.npz")):
        with np.load(f) as saved:
            for crop in saved["gray"][::50]:
                probes.append((torch.from_numpy(crop[None, None]).float() - 127.5) / 127.5)
    scores = []
    with torch.no_grad():
        for x in probes:
            got = native.run(None, {"grey": x.numpy()})[0].ravel()
            if got.shape != (2,) or not np.isfinite(got).all():
                raise ValueError("invalid ONNX output")
            expected = net(x).flatten()
            scores.append(
                float((expected.softmax(0) - torch.from_numpy(got).softmax(0)).abs().max())
            )
            errors.append(float(np.abs(expected.numpy() - got).max()))
    if max(errors) > 0.001 or max(scores) > 0.001:
        raise ValueError(errors)
    meta = dict(
        epoch=state["epoch"],
        scope="offline control only",
        max_logit_error=max(errors),
        max_score_error=max(scores),
        probes=len(probes),
        optimization="basic",
        scale="(grey - 127.5) / 127.5",
        shape=[1, 1, 72, 256],
        hashes={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in [ck, *paths]},
    )
    (folder / "parity.json").write_text(json.dumps(meta, indent=2))
    print(meta)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("folder", type=Path)
    export(p.parse_args().folder.resolve())
