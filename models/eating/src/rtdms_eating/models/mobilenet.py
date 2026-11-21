"""Build the baseline frame classifier."""

import torch
from torch import nn
from torchvision.models import MobileNet_V3_Small_Weights, mobilenet_v3_small


def build_model(num_classes: int = 3, pretrained: bool = True, dropout: float = 0.2) -> nn.Module:
    weights = MobileNet_V3_Small_Weights.IMAGENET1K_V1 if pretrained else None
    try:
        model = mobilenet_v3_small(weights=weights, dropout=dropout)
    except Exception as exc:
        if not pretrained:
            raise
        raise RuntimeError(
            "Could not initialize MobileNetV3-Small with IMAGENET1K_V1 weights. "
            "Check the torchvision weights cache or download access. "
            "Set pretrained: false only for an intentional scratch run."
        ) from exc
    model.classifier[-1] = nn.Linear(model.classifier[-1].in_features, num_classes)
    return model


class FrameWithFeatures(nn.Module):
    def __init__(self, model):
        super().__init__()
        self.model = model

    def forward(self, images):
        features = torch.flatten(self.model.avgpool(self.model.features(images)), 1)
        return self.model.classifier(features), features
