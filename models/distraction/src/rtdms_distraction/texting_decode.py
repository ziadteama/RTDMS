"""Local spatial features. A separate fitted temporal scorer is required for alerts."""

from math import isfinite

import numpy as np


def sigmoid(x):
    return 1 / (1 + np.exp(-np.clip(x, -60, 60)))


def features(maps, quality):
    """Return normalized location and raw evidence, or unavailable for bad tensors."""
    m = np.asarray(maps)
    if (
        m.shape != (5, 64, 64)
        or not np.issubdtype(m.dtype, np.floating)
        or not np.isfinite(m).all()
        or not isfinite(quality)
        or quality < 0
    ):
        return None
    phone, hand, w, h, action = sigmoid(m)
    # Decode local maxima only. Contact may be stronger on the second phone candidate.
    padded = np.pad(phone, 1, constant_values=-1)
    peaks = np.maximum.reduce([padded[y : y + 64, x : x + 64] for y in range(3) for x in range(3)])
    indices = np.flatnonzero((phone == peaks) & (phone > 0.1))
    if not len(indices):
        return dict(phone=0.0, contact=0.0, interaction=0.0, x=None, y=None)
    best = -1
    candidate = None
    for index in indices[np.argsort(phone.flat[indices])[-5:]]:
        i, j = divmod(int(index), 64)
        dx, dy = max(1, round(40 * float(w[i, j]))), max(1, round(40 * float(h[i, j])))
        contact = float(hand[max(0, i - dy) : i + dy + 1, max(0, j - dx) : j + dx + 1].max())
        joint = float(phone[i, j]) * contact * float(action[i, j])
        if joint > best:
            best = joint
            candidate = dict(
                phone=float(phone[i, j]),
                contact=contact,
                interaction=float(action[i, j]),
                x=(j + 0.5) / 64,
                y=(i + 0.5) / 64,
            )
    return candidate
