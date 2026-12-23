"""Export the frozen locator and linear classifier together, without training imports on Pi."""

import argparse
import hashlib
import json
from pathlib import Path

import numpy as np
import onnxruntime as ort
import torch
from texting_features import Evidence
from torch import nn


class Readout(nn.Module):
    def __init__(self, encoder, params):
        super().__init__()
        self.encoder = encoder
        for name in ("center", "scale", "weight"):
            self.register_buffer(name, torch.tensor(params[name], dtype=torch.float32))

    def forward(self, x):
        features = self.encoder(x)
        z = ((features - self.center) / self.scale).clamp(-6, 6)
        p = (z @ self.weight[:-1] + self.weight[-1]).sigmoid()
        return torch.stack([p, features[:, 2]], dim=1)


def export(root):
    torch.set_num_threads(1)
    folder = root / "context"
    params = json.loads((folder / "head.json").read_text())
    encoder = Evidence().eval()
    encoder.load_state_dict(
        torch.load(root / "pilot-roi/calibrated.pt", weights_only=True, map_location="cpu")
    )
    net = Readout(encoder, params).eval()
    torch.manual_seed(37)
    sample = torch.rand(1, 1, 176, 256) * 2 - 1
    dest = folder / "context.onnx"
    torch.onnx.export(
        net,
        sample,
        dest,
        dynamo=False,
        opset_version=17,
        input_names=["grey"],
        output_names=["interaction_and_support"],
    )
    opts = ort.SessionOptions()
    opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    opts.intra_op_num_threads = 1
    session = ort.InferenceSession(str(dest), opts, providers=["CPUExecutionProvider"])
    errors = []
    with torch.no_grad():
        for a in (sample, sample * 0, sample * 0 + 1, sample * 0 - 1, sample * 0.2):
            actual = session.run(None, {"grey": a.numpy()})[0]
            errors.append(float(np.max(np.abs(actual - net(a).numpy()))))
    if not np.isfinite(errors).all() or max(errors) > 0.001:
        raise ValueError(errors)
    bundle = dict(
        threshold=params["high"],
        synthetic_max_error=max(errors),
        sha256=hashlib.sha256(dest.read_bytes()).hexdigest(),
        bytes=dest.stat().st_size,
        scope="development only, no live activation",
    )
    (folder / "export.json").write_text(json.dumps(bundle, indent=2))
    print(bundle)


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    export(p.parse_args().root)
