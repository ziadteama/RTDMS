"""Offline localization checks. No alert threshold inferred from the validation split."""

import argparse
import hashlib
import json
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import torch
from texting_pilot import Locator, checked, load, measure
from torch import nn


def calibrate(net, x):
    """Refresh batch norm on unaugmented training images only. Never update learned weights."""
    net.eval()
    for layer in net.modules():
        if isinstance(layer, nn.BatchNorm2d):
            layer.reset_running_stats()
            layer.momentum = None
            layer.train()
    with torch.no_grad():
        for part in torch.randperm(len(x), generator=torch.Generator().manual_seed(520)).split(32):
            net(x[part])
    net.eval()


def export(net, folder, u, expected):
    net = net.cpu()
    u = u.cpu()
    with torch.no_grad():
        reference = torch.cat([net(im[None]).sigmoid() for im in u]).numpy()
    print("CUDA vs CPU", np.abs(reference - expected).max())
    out = folder / "locator.onnx"
    torch.onnx.export(
        net,
        u[:1].contiguous(),
        out,
        input_names=["grey"],
        output_names=["maps"],
        opset_version=17,
        dynamo=False,
    )
    cfg = ort.SessionOptions()
    cfg.intra_op_num_threads = 1
    cfg.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_BASIC
    session = ort.InferenceSession(str(out), cfg, providers=["CPUExecutionProvider"])
    maps = np.concatenate([session.run(None, {"grey": im[None]})[0] for im in u.cpu().numpy()])
    errors = np.abs(torch.from_numpy(maps).sigmoid().numpy() - expected)
    print(
        "CPU vs ONNX",
        np.abs(torch.from_numpy(maps).sigmoid().numpy() - reference).max(),
        "CUDA vs ONNX",
        errors.max(),
    )
    if not np.isfinite(errors).all() or errors.max() > 0.001:
        raise ValueError("parity failed")
    return dict(max_error=float(errors.max()), sha256=hashlib.sha256(out.read_bytes()).hexdigest())


def run(root):
    torch.backends.cudnn.allow_tf32 = False
    torch.backends.cuda.matmul.allow_tf32 = False
    cv2.setNumThreads(1)
    torch.set_num_threads(2)
    folder = root / "pilot-roi"
    net = Locator().cuda()
    state = torch.load(folder / "locator.pt", weights_only=True, map_location="cpu")
    net.load_state_dict(state["net"])
    rows = checked(root)
    x, _, train = load(root, rows, "train")
    u, _, val = load(root, rows, "val")
    calibrate(net, x)
    report = dict(epoch=state["epoch"], scope="rough localization only, provisional labels")
    with torch.no_grad():
        for name, t, m in [("train", x, train), ("val", u, val)]:
            preds = torch.cat([net(b).sigmoid() for b in t.split(16)]).cpu().numpy()
            report[name] = measure(preds, m)
    print(report, flush=True)
    report["export"] = export(net, folder, u, preds)
    torch.save(net.state_dict(), folder / "calibrated.pt")
    (folder / "calibrated.json").write_text(json.dumps(report, indent=2))
    print(report["export"])


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("root", type=Path)
    run(p.parse_args().root)
