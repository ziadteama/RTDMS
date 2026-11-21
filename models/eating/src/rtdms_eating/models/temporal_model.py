"""Trainable sequence classifier over frozen MobileNet features."""

from torch import nn

from rtdms_eating import CLASSES
from rtdms_eating.windows import FEATURE_DIM

NUM_CLASSES = len(CLASSES)


class TemporalHead(nn.Module):
    def __init__(
        self,
        in_features: int = FEATURE_DIM,
        hidden: int = 128,
        layers: int = 1,
        dropout: float = 0.2,
        classes: int = NUM_CLASSES,
    ) -> None:
        super().__init__()
        self.norm = nn.LayerNorm(in_features)
        self.gru = nn.GRU(
            in_features, hidden, layers, batch_first=True, dropout=dropout if layers > 1 else 0
        )
        self.dropout = nn.Dropout(dropout)
        self.classifier = nn.Linear(hidden, classes)

    def forward(self, features):
        _, hidden = self.gru(self.norm(features))
        return self.classifier(self.dropout(hidden[-1]))
