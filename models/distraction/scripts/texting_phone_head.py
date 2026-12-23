"""Frozen Large action backbone plus a trainable phone-center heatmap head."""

import torch
from texting_large import build as large_build
from torch import nn
from torch.nn import functional as F

FINE = 6
COARSE = 12
HEAT = (24, 32)


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.fine = nn.Conv2d(40, 32, 1)
        self.coarse = nn.Conv2d(112, 32, 1)
        self.dw = nn.Conv2d(64, 64, 3, padding=1, groups=64)
        self.pw = nn.Conv2d(64, 1, 1)
        nn.init.constant_(self.pw.bias, -2.0)

    def forward(self, fine, coarse):
        up = F.interpolate(self.coarse(coarse), size=fine.shape[-2:], mode="nearest")
        return self.pw(F.relu(self.dw(torch.cat([self.fine(fine), up], 1))))


class PhoneNet(nn.Module):
    def __init__(self, backbone):
        super().__init__()
        self.backbone = backbone
        self.head = Head()
        for p in self.backbone.parameters():
            p.requires_grad_(False)

    def extract(self, x):
        fine = coarse = None
        for i, layer in enumerate(self.backbone.features):
            x = layer(x)
            if i == FINE:
                fine = x
            elif i == COARSE:
                coarse = x
        logits = self.backbone.classifier(torch.flatten(self.backbone.avgpool(x), 1))
        return logits, fine, coarse

    def forward(self, x):
        logits, fine, coarse = self.extract(x)
        return logits, self.head(fine, coarse)

    def train(self, mode=True):
        super().train(mode)
        self.backbone.eval()
        return self


def build(path):
    net = PhoneNet(large_build(False))
    state = torch.load(path, map_location="cpu", weights_only=True)
    net.backbone.load_state_dict(state["net"])
    return net


def targets(boxes, size=HEAT):
    boxes = boxes.to(dtype=torch.float32)
    height, width = size
    empty = boxes.eq(0).all(-1)
    x1, y1, x2, y2 = boxes.unbind(-1)
    cx = (x1 + x2) * 0.5 * width
    cy = (y1 + y2) * 0.5 * height
    span = torch.maximum((x2 - x1).clamp_min(0) * width, (y2 - y1).clamp_min(0) * height)
    sigma = (0.3 * span).clamp_min(1)
    yy = torch.arange(height, device=boxes.device, dtype=boxes.dtype).view(1, height, 1)
    xx = torch.arange(width, device=boxes.device, dtype=boxes.dtype).view(1, 1, width)
    dist = (xx - cx[:, None, None]) ** 2 + (yy - cy[:, None, None]) ** 2
    heat = torch.exp(-dist / (2 * sigma[:, None, None] ** 2))
    heat = heat.masked_fill(empty[:, None, None], 0)
    iy = cy.round().clamp(0, height - 1).long()
    ix = cx.round().clamp(0, width - 1).long()
    heat[torch.arange(len(boxes), device=boxes.device), iy, ix] = (~empty).to(heat.dtype)
    return heat[:, None]


def loss(logits, boxes, weights):
    target = targets(boxes).to(device=logits.device, dtype=logits.dtype)
    pred = logits.sigmoid()
    pos = target.eq(1)
    neg = target.lt(1)
    pos_loss = -F.logsigmoid(logits) * (1 - pred).square() * pos
    neg_loss = -F.logsigmoid(-logits) * pred.square() * (1 - target).pow(4) * neg
    per = (pos_loss + neg_loss).flatten(1).sum(1) / pos.flatten(1).sum(1).clamp_min(1)
    weights = weights.to(device=logits.device, dtype=logits.dtype)
    return (per * weights).sum() / weights.sum().clamp_min(1e-6)


def export(net, path, x=None):
    net = net.eval()
    if x is None:
        x = torch.zeros(1, 1, 192, 256)
    torch.onnx.export(
        net,
        x[:1],
        path,
        input_names=["grey"],
        output_names=["action", "heatmap"],
        dynamic_axes={"grey": {0: "batch"}, "action": {0: "batch"}, "heatmap": {0: "batch"}},
        opset_version=17,
        dynamo=False,
    )
    return path
