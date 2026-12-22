"""X3D-S (Feichtenhofer 2020), named like the PyTorchVideo checkpoint so its weights load.

Those weights were trained on Kinetics-400.

Pretrained on 13 pictures at 5 per second, which is the rate our windows already use. 2.1 M weights
here, because the 2048-wide head is dropped.
"""

from __future__ import annotations

import sys
from pathlib import Path

import torch
import torch.nn.functional as F
from torch import nn

sys.path.insert(0, str(Path(__file__).resolve().parent))
from episodes import ROOT  # noqa: E402

WEIGHTS = ROOT / "weights/x3d/X3D_S.pyth"


class SE(nn.Module):
    def __init__(self, c: int):
        super().__init__()
        r = max(8, int(c / 16 + 4) // 8 * 8)
        r += 8 if r < 0.9 * c / 16 else 0
        self.block = nn.Sequential(nn.Conv3d(c, r, 1), nn.ReLU(), nn.Conv3d(r, c, 1), nn.Sigmoid())

    def forward(self, x):
        return x * self.block(x.mean((2, 3, 4), keepdim=True))


class Branch(nn.Module):
    def __init__(self, a: int, m: int, b: int, stride: int, se: bool):
        super().__init__()
        self.conv_a, self.norm_a = nn.Conv3d(a, m, 1, bias=False), nn.BatchNorm3d(m)
        self.conv_b = nn.Conv3d(m, m, 3, (1, stride, stride), 1, groups=m, bias=False)
        self.norm_b = nn.Sequential(nn.BatchNorm3d(m), SE(m) if se else nn.Identity())
        self.conv_c, self.norm_c = nn.Conv3d(m, b, 1, bias=False), nn.BatchNorm3d(b)

    def forward(self, x):
        x = F.relu(self.norm_a(self.conv_a(x)))
        x = self.norm_b(self.conv_b(x))
        return self.norm_c(self.conv_c(x * torch.sigmoid(x)))


class Block(nn.Module):
    def __init__(self, a: int, m: int, b: int, stride: int, se: bool):
        super().__init__()
        self.branch2 = Branch(a, m, b, stride, se)
        if stride > 1:
            self.branch1_conv = nn.Conv3d(a, b, 1, (1, stride, stride), bias=False)
            if a != b:
                self.branch1_norm = nn.BatchNorm3d(b)

    def forward(self, x):
        y = self.branch2(x)
        if hasattr(self, "branch1_conv"):
            x = self.branch1_conv(x)
            if hasattr(self, "branch1_norm"):
                x = self.branch1_norm(x)
        return F.relu(x + y)


class Conv21(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv_t = nn.Conv3d(3, 24, (1, 3, 3), (1, 2, 2), (0, 1, 1), bias=False)
        self.conv_xy = nn.Conv3d(24, 24, (5, 1, 1), 1, (2, 0, 0), groups=24, bias=False)

    def forward(self, x):
        return self.conv_xy(self.conv_t(x))


class Stem(nn.Module):
    def __init__(self):
        super().__init__()
        self.conv, self.norm = Conv21(), nn.BatchNorm3d(24)

    def forward(self, x):
        return F.relu(self.norm(self.conv(x)))


class Stage(nn.Module):
    def __init__(self, a: int, b: int, depth: int):
        super().__init__()
        m = int(2.25 * b)
        self.res_blocks = nn.Sequential(*[Block(b if i else a, m, b, 1 if i else 2, i % 2 == 0)
                                          for i in range(depth)])

    def forward(self, x):
        return self.res_blocks(x)


class X3D(nn.Module):
    """(batch, 1, time, H, W) grey in 0..1 -> class scores."""

    def __init__(self, classes: int, pretrained: bool = True):
        super().__init__()
        self.blocks = nn.ModuleList([Stem(), Stage(24, 24, 3), Stage(24, 48, 5),
                                     Stage(48, 96, 11), Stage(96, 192, 7)])
        self.pre_conv, self.pre_norm = nn.Conv3d(192, 432, 1, bias=False), nn.BatchNorm3d(432)
        self.fc = nn.Sequential(nn.Dropout(0.5), nn.Linear(432, classes))
        if pretrained:
            state = torch.load(WEIGHTS, map_location="cpu", weights_only=True)["model_state"]
            state = {k.replace("blocks.5.pool.", ""): v for k, v in state.items()
                     if "proj" not in k and "post_conv" not in k}
            missing, extra = self.load_state_dict(state, strict=False)
            assert not extra and set(missing) == {"fc.1.weight", "fc.1.bias"}, (missing, extra)
            # Grey input: the same picture went into all three colour planes, so sum them once.
            stem = self.blocks[0].conv
            grey = nn.Conv3d(1, 24, (1, 3, 3), (1, 2, 2), (0, 1, 1), bias=False)
            grey.weight.data = stem.conv_t.weight.data.sum(1, keepdim=True)
            stem.conv_t = grey

    def forward(self, x):
        x = (x - 0.45) / 0.225
        for b in self.blocks:
            x = b(x)
        return self.fc(F.relu(self.pre_norm(self.pre_conv(x))).mean((2, 3, 4)))


# ---- the same network written with 2D layers only ------------------------------------------
# OpenCV 4.14 gives wrong numbers for the 3D version and NCNN is about 20 times slower on it.


def _conv(weight, bias, groups=1, stride=1, pad=0):
    c = nn.Conv2d(weight.shape[1] * groups, weight.shape[0], weight.shape[-1], stride, pad,
                  groups=groups, bias=bias is not None)
    c.weight.data = weight.clone()
    if bias is not None:
        c.bias.data = bias.clone()
    return c


def _fold(weight, bn):
    """Convolution weight with its batch normalisation folded in."""
    g = bn.weight / torch.sqrt(bn.running_var + bn.eps)
    return weight * g.reshape(-1, *[1] * (weight.dim() - 1)), bn.bias - bn.running_mean * g


def _point(weight, bn):
    weight, bias = _fold(weight, bn)
    return _conv(weight[:, :, 0], bias)


class _Time(nn.Module):
    """Depthwise 3D convolution as one 2D convolution per time offset, summed after shifting."""

    def __init__(self, weight, bias, stride, pad):
        super().__init__()
        self.r = weight.shape[2] // 2
        self.convs = nn.ModuleList([
            _conv(weight[:, :, k], bias if k == self.r else None, len(weight), stride, pad)
            for k in range(weight.shape[2])])

    def forward(self, x):
        out = self.convs[self.r](x)
        for k, conv in enumerate(self.convs):
            d = k - self.r
            if d:
                y = conv(x)
                gap = y[:abs(d)] * 0
                out = out + (torch.cat([y[d:], gap]) if d > 0 else torch.cat([gap, y[:d]]))
        return out


def _mean(x):
    """Mean over time and space. OpenCV 4.14 is wrong when it averages over the batch axis."""
    return x.mean((2, 3), keepdim=True).permute(2, 1, 0, 3).mean((2, 3), keepdim=True)


class _FlatBlock(nn.Module):
    def __init__(self, b: Block):
        super().__init__()
        r, s = b.branch2, b.branch2.conv_b.stride[1]
        self.a = _point(r.conv_a.weight, r.norm_a)
        self.b = _Time(*_fold(r.conv_b.weight, r.norm_b[0]), s, 1)
        self.c = _point(r.conv_c.weight, r.norm_c)
        self.se = None
        if isinstance(r.norm_b[1], SE):
            p, q = r.norm_b[1].block[0], r.norm_b[1].block[2]
            self.se = nn.Sequential(_conv(p.weight[:, :, 0], p.bias), nn.ReLU(),
                                    _conv(q.weight[:, :, 0], q.bias), nn.Sigmoid())
        self.skip = None
        if hasattr(b, "branch1_conv"):
            w, bias = b.branch1_conv.weight, None
            if hasattr(b, "branch1_norm"):
                w, bias = _fold(w, b.branch1_norm)
            self.skip = _conv(w[:, :, 0], bias, stride=s)

    def forward(self, x):
        y = self.b(F.relu(self.a(x)))
        if self.se is not None:
            y = y * self.se(_mean(y))
        y = self.c(y * torch.sigmoid(y))
        return F.relu(y + (x if self.skip is None else self.skip(x)))


class Flat(nn.Module):
    """(time, 1, H, W) grey in 0..1 -> (1, classes) probabilities. Same answers as X3D."""

    def __init__(self, net: X3D):
        super().__init__()
        stem = net.blocks[0]
        self.first = _conv(stem.conv.conv_t.weight[:, :, 0], None, stride=2, pad=1)
        self.time = _Time(*_fold(stem.conv.conv_xy.weight, stem.norm), 1, 0)
        self.body = nn.Sequential(*[_FlatBlock(b) for s in net.blocks[1:] for b in s.res_blocks])
        w, bias = _fold(net.pre_conv.weight, net.pre_norm)
        self.last, self.fc = _conv(w[:, :, 0], bias), net.fc[1]

    def forward(self, x):
        x = F.relu(self.time(self.first((x - 0.45) / 0.225)))
        x = _mean(F.relu(self.last(self.body(x))))
        return self.fc(x.flatten(1)).softmax(-1)
