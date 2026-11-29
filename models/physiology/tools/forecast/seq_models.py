"""Small CPU sequence models and fold-local training for E3."""

from __future__ import annotations

import random

import numpy as np
from scipy.special import expit


def _torch():
    import torch
    import torch.nn as nn
    return torch, nn


def _head(in_features: int, with_time: bool):
    torch, nn = _torch()
    return nn.Linear(in_features + int(with_time), 1)


def _check_params(model) -> None:
    count = sum(p.numel() for p in model.parameters() if p.requires_grad)
    if count > 50_000:
        raise ValueError(f"sequence model has {count} trainable parameters")
    model.parameter_count = count


def make_model(kind: str, with_time: bool = False):
    torch, nn = _torch()

    class Cnn(nn.Module):
        def __init__(self):
            super().__init__()
            self.body = nn.Sequential(
                nn.Conv1d(2, 16, 5, stride=2, padding=2), nn.ReLU(),
                nn.Conv1d(16, 24, 5, stride=2, padding=2), nn.ReLU(),
                nn.Conv1d(24, 32, 5, stride=2, padding=2), nn.ReLU(),
                nn.AdaptiveAvgPool1d(1),
            )
            self.head = _head(32, with_time)

        def forward(self, x, time=None):
            z = self.body(x).squeeze(-1)
            if self.head.in_features > 32:
                z = torch.cat((z, time[:, None]), dim=1)
            return self.head(z).squeeze(1)

    class Gru(nn.Module):
        def __init__(self):
            super().__init__()
            self.gru = nn.GRU(2, 32, batch_first=True)
            self.head = _head(32, with_time)

        def forward(self, x, time=None):
            _, h = self.gru(x.transpose(1, 2))
            z = h[-1]
            if self.head.in_features > 32:
                z = torch.cat((z, time[:, None]), dim=1)
            return self.head(z).squeeze(1)

    if kind not in {"cnn", "gru"}:
        raise ValueError(f"unknown sequence model: {kind}")
    model = Cnn() if kind == "cnn" else Gru()
    _check_params(model)
    return model


def train_model(model, x, times, y, train_idx, val_idx, seed: int, max_epochs: int):
    torch, _ = _torch()
    from sklearn.metrics import roc_auc_score

    random.seed(seed); np.random.seed(seed); torch.manual_seed(seed)
    torch.set_num_threads(4)
    device = torch.device("cpu")
    model.to(device)
    train_y = torch.as_tensor(y[train_idx], dtype=torch.float32)
    positives = float(train_y.sum())
    negatives = max(float(len(train_y)) - positives, 1.0)
    weight = torch.tensor([negatives / max(positives, 1.0)], dtype=torch.float32)
    loss_fn = torch.nn.BCEWithLogitsLoss(pos_weight=weight)
    opt = torch.optim.Adam(model.parameters(), lr=2e-3)
    order = np.asarray(train_idx)[::3]
    best_state, best_score, stale, epochs = None, -np.inf, 0, 0
    for epoch in range(max_epochs):
        model.train()
        permutation = np.random.default_rng(seed + epoch).permutation(order)
        for start in range(0, len(permutation), 256):
            batch = permutation[start:start + 256]
            xb = torch.as_tensor(x[batch], dtype=torch.float32)
            tb = torch.as_tensor(times[batch], dtype=torch.float32)
            target = torch.as_tensor(y[batch], dtype=torch.float32)
            opt.zero_grad(); loss_fn(model(xb, tb), target).backward(); opt.step()
        model.eval()
        with torch.no_grad():
            logits = model(torch.as_tensor(x[val_idx], dtype=torch.float32),
                           torch.as_tensor(times[val_idx], dtype=torch.float32)).numpy()
        score = (roc_auc_score(y[val_idx], logits) if len(np.unique(y[val_idx])) == 2
                 else -float(np.mean(expit(logits) - y[val_idx]) ** 2))
        epochs = epoch + 1
        if score > best_score + 1e-5:
            best_score, stale = score, 0
            best_state = {k: v.detach().clone() for k, v in model.state_dict().items()}
        else:
            stale += 1
            if stale >= 4:
                break
    if best_state is not None:
        model.load_state_dict(best_state)
    return model, epochs


def predict(model, x, times):
    torch, _ = _torch()
    model.eval()
    with torch.no_grad():
        logits = model(torch.as_tensor(x, dtype=torch.float32),
                       torch.as_tensor(times, dtype=torch.float32)).numpy()
    return expit(logits)
