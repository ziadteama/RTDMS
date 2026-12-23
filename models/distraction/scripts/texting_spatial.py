"""Laptop-only spatial model. Only verified box/contact labels supervise these heads."""

import torch
from torch import nn
from torch.nn import functional as F
from torchvision.models import mobilenet_v3_small


class Spatial(nn.Module):
    """Shared grey encoder. Stride-four phone and contact heatmaps plus size and action."""

    def __init__(self):
        super().__init__()
        self.encoder = mobilenet_v3_small(weights=None).features[:9]
        self.encoder[0][0] = nn.Conv2d(1, 16, 3, 2, 1, bias=False)
        self.project = nn.ModuleList(nn.Conv2d(c, 32, 1) for c in [16, 24, 48])
        self.head = nn.Sequential(nn.Conv2d(32, 32, 3, padding=1), nn.ReLU(), nn.Conv2d(32, 5, 1))
        self.quality = nn.Sequential(nn.AdaptiveAvgPool2d(1), nn.Flatten(), nn.Linear(48, 1))

    def forward(self, x):
        taps = []
        for i, block in enumerate(self.encoder):
            x = block(x)
            if i in {1, 3, 8}:
                taps.append(x)
        fine, medium, coarse = [layer(t) for layer, t in zip(self.project, taps, strict=True)]
        fine = fine + F.interpolate(medium, scale_factor=2, mode="nearest")
        fine = fine + F.interpolate(coarse, scale_factor=4, mode="nearest")
        return self.head(fine), self.quality(x)


def encode(rows, size=64):
    """Normalized xywh and contact xy. None = unknown, empty list = confirmed absent."""
    target = torch.zeros(len(rows), 5, size, size)
    mask = torch.zeros_like(target)
    for n, row in enumerate(rows):
        for channel, field in enumerate(("phone", "contact")):
            point = row.get(field)
            if point is None:
                continue
            mask[n, channel] = 1
            if point == []:
                continue
            if any(not 0 <= v <= 1 for v in point):
                raise ValueError("invalid coordinates")
            if channel == 0:
                left, top, w, h = point
                if w <= 0 or h <= 0 or left + w > 1 or top + h > 1:
                    raise ValueError("invalid box")
                x, y = left + w / 2, top + h / 2
            else:
                x, y = point
            i, j = min(int(y * size), size - 1), min(int(x * size), size - 1)
            target[n, channel, i, j] = 1
            if channel == 0:
                target[n, 2:4, i, j] = torch.tensor([w, h])
                mask[n, 2:4, i, j] = 1
                action = row.get("interaction")
                if type(action) is bool:
                    target[n, 4, i, j] = float(action)
                    mask[n, 4, i, j] = 1
    return target, mask


def objective(output, rows):
    scores, quality = output
    truth, mask = (a.to(scores) for a in encode(rows, scores.shape[-1]))
    error = F.binary_cross_entropy_with_logits(scores, truth, reduction="none")
    pt = torch.exp(-error[:, :2])
    heat = (error[:, :2] * (1 - pt).square() * mask[:, :2]).sum() / truth[:, :2].sum().clamp(min=1)
    size = ((scores[:, 2:4].sigmoid() - truth[:, 2:4]).abs() * mask[:, 2:4]).sum()
    action = (error[:, 4] * mask[:, 4]).sum()
    known = quality.new_tensor([r.get("usable") is not None for r in rows])
    usable = quality.new_tensor([bool(r.get("usable")) for r in rows])
    q = F.binary_cross_entropy_with_logits(quality.flatten(), usable, reduction="none")
    return heat + (size + action + (q * known).sum()) / len(rows)


def smoke():
    torch.manual_seed(120)
    net = Spatial().cuda()
    opt = torch.optim.AdamW(net.parameters(), lr=0.0003)
    x = torch.zeros(2, 1, 256, 256, device="cuda")
    x[0, 0, 128:192, 128:160] = 1
    rows = [
        dict(phone=[0.5, 0.5, 0.125, 0.25], contact=[0.5, 0.6], interaction=True, usable=True),
        dict(phone=[], contact=[], usable=True),
    ]
    for i in range(30):
        opt.zero_grad()
        out = net(x)
        loss = objective(out, rows)
        if i == 0:
            initial = loss.item()
        loss.backward()
        opt.step()
    if not 0 <= loss.item() < initial or out[0].shape != (2, 5, 64, 64):
        raise ValueError("spatial training smoke failed")
    print("synthetic only", initial, loss.item())


if __name__ == "__main__":
    smoke()
