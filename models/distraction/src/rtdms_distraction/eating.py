"""Bite signals: how the hand and the mouth move around a hand-at-mouth moment.

Eating shows as short bites, not as a lasting pose: the hand reaches the mouth, stays about a
second, and leaves; then the driver chews with both hands free. So a decision is made per
hand-at-mouth moment, from the last few seconds of motion. The same code builds the training
data and runs live.
"""

from __future__ import annotations

from collections import deque

import cv2
import numpy as np

HAND_EXT = 0.35  # the hand lies this share of the forearm beyond the wrist
NEAR = 1.25  # hand to mouth, in face heights (same gate as the drinking check)
KP_MIN = 0.3
STEP_S = 0.2  # window grid: independent of how often pose really runs (10 / s or 6.7 / s)
WINDOW_S = 4.0
STEPS = int(WINDOW_S / STEP_S)
AFTER_S = 0.6  # wait this long after the hand leaves, so the model sees it leave
REPEAT_S = 1.5  # a hand that stays at the mouth is judged again this often
MIN_NEAR = 2  # samples; one single hit is usually a pose slip
FRAMES, SIZE = 8, 128  # pictures per window, pixels
CROP_SIDE, CROP_DOWN = 3.6, 0.5  # face heights: face, hand and forearm

FEATURES = (
    "near_x", "near_y", "near_d", "near_ex", "near_ey", "near_ok",
    "far_x", "far_y", "far_d", "far_ok",
    "mesh", "mouth_open", "mouth_width", "chin", "yaw", "pitch",
    "head_x", "head_y",
)


def _unit(v: float, lim: float = 4.0) -> float:
    return float(np.clip(v, -lim, lim)) if np.isfinite(v) else 0.0


def features(mouth: np.ndarray, fh: float, lm: np.ndarray | None,
             kp: np.ndarray | None) -> tuple[np.ndarray, float]:
    """(feature row, distance of the nearer hand to the mouth in face heights; inf if unseen).

    x is mirrored so the nearer hand is always on the same side: left and right hands look alike.
    """
    row = dict.fromkeys(FEATURES, 0.0)
    hands = []
    seen = np.zeros(17, bool) if kp is None else np.isfinite(kp).all(1) & (kp[:, 2] >= KP_MIN)
    if kp is not None:
        for elbow, wrist in ((7, 9), (8, 10)):
            if not seen[wrist]:
                continue
            hand = kp[wrist, :2].astype(float)
            bend = np.zeros(2)
            if seen[elbow]:
                bend = (kp[wrist, :2] - kp[elbow, :2]).astype(float)
                hand = hand + HAND_EXT * bend
            rel = (hand - mouth) / fh
            hands.append((float(np.hypot(*rel)), rel, bend / fh))
    hands.sort(key=lambda h: h[0])
    side = 0.0  # no hand: left and right are not defined, so the signed values stay 0
    if hands:
        d, rel, bend = hands[0]
        side = -1.0 if rel[0] - 0.5 * bend[0] > 0 else 1.0  # which side the arm comes from
        row.update(near_x=_unit(side * rel[0]), near_y=_unit(rel[1]), near_d=_unit(d),
                   near_ex=_unit(side * bend[0]), near_ey=_unit(bend[1]), near_ok=1.0)
    if len(hands) > 1:
        d2, rel, _ = hands[1]
        row.update(far_x=_unit(side * rel[0]), far_y=_unit(rel[1]), far_d=_unit(d2), far_ok=1.0)
    if lm is not None:
        eyes = (lm[33] + lm[263]) / 2
        width = max(1.0, float(np.linalg.norm(lm[454] - lm[234])))
        row.update(
            mesh=1.0,
            mouth_open=_unit(10 * float(np.linalg.norm(lm[13] - lm[14])) / fh),
            mouth_width=_unit(4 * float(np.linalg.norm(lm[61] - lm[291])) / fh),
            chin=_unit(5 * float(np.linalg.norm(lm[14] - lm[152])) / fh),
            yaw=_unit(side * 4 * float(lm[1, 0] - (lm[234, 0] + lm[454, 0]) / 2) / width),
            pitch=_unit(4 * float(lm[1, 1] - eyes[1]) / fh),
        )
    if seen[5] and seen[6]:
        mid = (kp[5, :2] + kp[6, :2]) / 2
        row.update(head_x=_unit(side * (mouth[0] - mid[0]) / fh),
                   head_y=_unit((mouth[1] - mid[1]) / fh))
    return np.array([row[f] for f in FEATURES], np.float32), hands[0][0] if hands else np.inf


def frame_steps() -> np.ndarray:
    """Which window steps get a picture: evenly spread, always including the newest."""
    return np.linspace(STEPS - 1, 0, FRAMES).round().astype(int)[::-1]


def crop(gray: np.ndarray, mouth, fh: float) -> np.ndarray:
    """Square around the mouth, edge pixels repeated outside the image, contrast stretched."""
    side = max(8, int(round(CROP_SIDE * fh)))
    x = int(round(mouth[0] - side / 2))
    y = int(round(mouth[1] + CROP_DOWN * fh - side / 2))
    h, w = gray.shape
    pad = [max(0, -y), max(0, y + side - h), max(0, -x), max(0, x + side - w)]
    part = gray[max(0, y):max(0, min(h, y + side)), max(0, x):max(0, min(w, x + side))]
    if part.size == 0:
        return np.zeros((SIZE, SIZE), np.uint8)
    part = cv2.copyMakeBorder(part, *pad, cv2.BORDER_REPLICATE)
    small = cv2.resize(part, (SIZE, SIZE), interpolation=cv2.INTER_AREA)
    lo, hi = np.percentile(small, (1, 99))
    if hi - lo < 8:
        return small
    return np.clip((small.astype(np.float32) - lo) * (255 / (hi - lo)), 0, 255).astype(np.uint8)


class BiteTracker:
    """Keeps the last WINDOW_S of samples and says when a hand-at-mouth moment is due a verdict."""

    def __init__(self, near: float = NEAR):
        self.near_k = near
        self.rows: deque = deque()  # (t, feature row, extra)
        self.start: float | None = None  # current hand-at-mouth moment
        self.last_near = -1e9
        self.hits = 0
        self.judged = -1e9
        self.near = False

    def step(self, t: float, mouth, fh, lm, kp, extra=None) -> bool:
        """Add one sample. True when the window should be classified now."""
        if mouth is None or not fh or not fh > 1:
            row, d = np.zeros(len(FEATURES), np.float32), np.inf
        else:
            row, d = features(np.asarray(mouth, float), float(fh), lm, kp)
        self.rows.append((t, row, extra))
        while self.rows and t - self.rows[0][0] > WINDOW_S + STEP_S:
            self.rows.popleft()
        self.near = d <= self.near_k
        if self.near:
            if self.start is None:
                self.start, self.hits = t, 0
            self.hits += 1
            self.last_near = t
        if self.start is None or self.hits < MIN_NEAR:
            if self.start is not None and t - self.last_near > AFTER_S:
                self.start = None
            return False
        if t - self.last_near >= AFTER_S:  # the hand has left
            self.start = None
            due = self.judged < self.last_near
        else:
            due = t - max(self.judged, self.start) >= REPEAT_S
        if due:
            self.judged = t
        return due

    def window(self) -> tuple[np.ndarray, list]:
        """(STEPS, features) and the extras on a fixed time grid, newest last."""
        times = np.array([r[0] for r in self.rows])
        grid = times[-1] - STEP_S * np.arange(STEPS - 1, -1, -1)
        idx = np.abs(times[None] - grid[:, None]).argmin(1)
        x = np.stack([self.rows[i][1] for i in idx])
        old = grid < times[0] - STEP_S / 2  # before the history starts
        x[old] = 0
        return x, [None if o else self.rows[i][2] for i, o in zip(idx, old, strict=True)]
