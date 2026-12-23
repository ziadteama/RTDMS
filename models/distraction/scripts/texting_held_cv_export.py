"""ONNX export + params / GFLOPs / CPU latency for the fold-0 held-phone classifier."""
from __future__ import annotations

import time
from pathlib import Path

import numpy as np


class _Gray(__import__("torch").nn.Module):
    """Wrap net: 1-channel 0-1 input -> softmax."""

    def __init__(self, net):
        super().__init__()
        self.net = net

    def forward(self, x):
        o = self.net(x.expand(-1, 3, -1, -1))
        return o[0] if isinstance(o, tuple) else o.softmax(1)


def export_fold0(net, size: int, path: Path, runs: int = 100) -> dict:
    import onnxruntime as ort
    import torch
    from ultralytics.utils.torch_utils import get_flops
    net = net.cpu().eval()
    params = sum(p.numel() for p in net.parameters())
    gflops = float(get_flops(net, size))
    wrap = _Gray(net).eval()
    x = torch.zeros(1, 1, size, size)
    torch.onnx.export(wrap, x, str(path), input_names=["x"], output_names=["p"], opset_version=17,
                      dynamo=False)
    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 1
    sess = ort.InferenceSession(str(path), opts, providers=["CPUExecutionProvider"])
    xi = np.random.default_rng(0).random((1, 1, size, size), dtype=np.float32)
    for _ in range(10):
        sess.run(None, {"x": xi})
    t = time.perf_counter()
    for _ in range(runs):
        sess.run(None, {"x": xi})
    ms = (time.perf_counter() - t) / runs * 1000
    return {"params": params, "gflops": gflops, "onnx_cpu_ms_1thread": ms}
