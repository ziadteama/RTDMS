"""Synthetic checks for the frozen-backbone phone center heatmap head."""

import sys
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
torch = pytest.importorskip("torch")
pytest.importorskip("onnxruntime")
from texting_large import build as large_build  # noqa: E402
from texting_phone_head import build, export, loss  # noqa: E402
from texting_wide_data import OUT  # noqa: E402
from torch import nn  # noqa: E402


def ckpt(tmp_path):
    torch.manual_seed(7)
    net = large_build(False)
    path = tmp_path / "best.pt"
    torch.save(dict(net=net.state_dict()), path)
    return path, net


def grey(n=2):
    torch.manual_seed(11)
    return torch.randn(n, 1, 192, 256)


def test_out_means_wide_data():
    assert OUT.name == "syndd-wide"


def test_parity_shape_extract_head(tmp_path):
    path, raw = ckpt(tmp_path)
    raw.eval()
    net = build(path).eval()
    x = grey()
    with torch.no_grad():
        expect = raw(x)
        action, heat = net(x)
        logits, fine, coarse = net.extract(x)
        headed = net.head(fine, coarse)
    assert action.shape == (2, 8) and heat.shape == (2, 1, 24, 32)
    assert fine.shape == (2, 40, 24, 32) and coarse.shape == (2, 112, 12, 16)
    assert torch.equal(action, expect) and torch.equal(logits, expect)
    assert torch.equal(headed, heat)


def test_gradients_backbone_frozen_bn_eval(tmp_path):
    path, _ = ckpt(tmp_path)
    net = build(path)
    net.train()
    assert net.training and not net.backbone.training
    assert all(not m.training for m in net.backbone.modules() if isinstance(m, nn.BatchNorm2d))
    assert all(not p.requires_grad for p in net.backbone.parameters())
    action, heat = net(grey())
    heat.square().mean().backward()
    assert all(p.grad is None for p in net.backbone.parameters())
    grads = [p.grad for p in net.head.parameters()]
    assert any(g is not None and torch.isfinite(g).all() and g.abs().sum() > 0 for g in grads)
    assert action.shape == (2, 8)


def test_loss_empty_boxes_and_centers(tmp_path):
    path, _ = ckpt(tmp_path)
    net = build(path).eval()
    with torch.no_grad():
        _, heat = net(grey(3))
    boxes = torch.tensor([[0.25, 0.25, 0.50, 0.50], [0.0, 0.0, 0.0, 0.0], [0.60, 0.10, 0.90, 0.40]])
    weights = torch.tensor([1.0, 2.0, 0.5])
    value = loss(heat, boxes, weights)
    assert value.ndim == 0 and torch.isfinite(value)
    empty = loss(heat, torch.zeros(3, 4), torch.ones(3))
    assert torch.isfinite(empty)
    peaked = torch.full_like(heat, -8.0)
    peaked[0, 0, 9, 12] = 8.0
    peaked[2, 0, 6, 24] = 8.0
    good = loss(peaked, boxes, weights)
    shifted = peaked.clone()
    shifted[0, 0, 9, 12] = -8.0
    shifted[0, 0, 0, 0] = 8.0
    assert good < loss(shifted, boxes, weights)
    hot_neg = torch.full((3, 1, 24, 32), 8.0)
    cold_neg = torch.full((3, 1, 24, 32), -8.0)
    assert loss(cold_neg, torch.zeros(3, 4), torch.ones(3)) < loss(
        hot_neg, torch.zeros(3, 4), torch.ones(3)
    )


def test_onnx_dynamic_batch(tmp_path):
    import numpy as np
    import onnxruntime as ort

    path, raw = ckpt(tmp_path)
    raw.eval()
    net = build(path).eval()
    x = grey(1)
    file = tmp_path / "phone.onnx"
    export(net, file, x)
    session = ort.InferenceSession(str(file), providers=["CPUExecutionProvider"])
    assert [i.name for i in session.get_inputs()] == ["grey"]
    assert [o.name for o in session.get_outputs()] == ["action", "heatmap"]
    batch = grey(2).numpy()
    action, heat = session.run(None, {"grey": batch})
    with torch.no_grad():
        ref_a, ref_h = net(torch.from_numpy(batch))
        raw_a = raw(torch.from_numpy(batch))
    assert action.shape == (2, 8) and heat.shape == (2, 1, 24, 32)
    assert np.max(np.abs(action - ref_a.numpy())) < 1e-4
    assert np.max(np.abs(heat - ref_h.numpy())) < 1e-4
    assert np.max(np.abs(action - raw_a.numpy())) < 1e-4
