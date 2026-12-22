"""The bite model: movement of hand and mouth (numpy) plus 16 small pictures (OpenCV DNN).

    judge = load_judge(Path("models/eating_v1"))
    p = judge(x, pictures)      # from BiteTracker.window(); P(this hand-at-mouth moment is a bite)

Loading runs a stored example and compares the answer: OpenCV 4 gives silently wrong numbers for
some network layers, and a wrong answer is worse than no eating check.
"""

from __future__ import annotations

import json
from pathlib import Path

import cv2
import numpy as np

from .eating import STEPS, frame_steps

BITE = 1  # class order: other, bite, drink, call, yawn, hand
CLIP, EDGE = 16, 8  # newest pictures used; pixels cut from each side of the 128 px picture


def _sigmoid(v):
    return 1 / (1 + np.exp(-v))


def _softmax(v):
    e = np.exp(v - v.max(-1, keepdims=True))
    return e / e.sum(-1, keepdims=True)


def _gru(x, w_in, w_h, b_in, b_h):
    """PyTorch GRU, one direction. x: (time, in) -> (time, hidden)."""
    h = np.zeros(w_h.shape[1], np.float32)
    out = []
    for row in x @ w_in.T + b_in:
        r1, z1, n1 = np.split(row, 3)
        r2, z2, n2 = np.split(w_h @ h + b_h, 3)
        z = _sigmoid(z1 + z2)
        h = (1 - z) * np.tanh(n1 + _sigmoid(r1 + r2) * n2) + z * h
        out.append(h)
    return np.array(out)


def _conv(x, w, b):
    """1D convolution over time, kernel 3, zero padding, then ReLU. x: (time, in)."""
    p = np.pad(x, ((1, 1), (0, 0)))
    y = sum(p[k:k + len(x)] @ w[:, :, k].T for k in range(3))
    return np.maximum(y + b, 0)


def motion_scores(x: np.ndarray, nets: list[dict]) -> np.ndarray:
    """Class probabilities from the movement rows, averaged over the trained copies."""
    out = []
    for n in nets:
        z = _conv(_conv(x, n["motion.0.weight"], n["motion.0.bias"]),
                  n["motion.2.weight"], n["motion.2.bias"])[frame_steps()]
        g = [n[f"gru.{k}_l0"] for k in ("weight_ih", "weight_hh", "bias_ih", "bias_hh")]
        r = [n[f"gru.{k}_l0_reverse"] for k in ("weight_ih", "weight_hh", "bias_ih", "bias_hh")]
        h = np.concatenate([_gru(z, *g), _gru(z[::-1], *r)[::-1]], 1)
        out.append(_softmax(n["head.weight"] @ np.concatenate([h.mean(0), h.max(0)])
                            + n["head.bias"]))
    return np.mean(out, 0)


def clip_input(pictures: list) -> np.ndarray:
    """(16, 1, 112, 112) in 0..1; a moment without a picture stays black, as in training."""
    out = np.zeros((CLIP, 1, 128 - 2 * EDGE, 128 - 2 * EDGE), np.float32)
    for k, pic in enumerate(pictures[-CLIP:]):
        if pic is not None:
            out[k, 0] = pic[EDGE:-EDGE, EDGE:-EDGE].astype(np.float32) / 255
    return out


class Judge:
    def __init__(self, folder: Path):
        folder = Path(folder)
        params = json.loads((folder / "eating_params.json").read_text())
        self.threshold = float(params["threshold"])
        self.motion_weight = float(params["motion_weight"])
        with np.load(folder / params["motion"], allow_pickle=False) as d:
            self.nets = [{k.split("/", 1)[1]: d[k] for k in d.files if k.startswith(f"{s}/")}
                         for s in range(params["motion_copies"])]
        self.net = cv2.dnn.readNetFromONNX(str(folder / params["video"]))
        with np.load(folder / params["check"], allow_pickle=False) as d:
            got, want = self(d["x"], list(d["pictures"])), float(d["p"])
        if not abs(got - want) < 0.01:
            raise RuntimeError(f"bite model answers {got:.3f}, expected {want:.3f}: "
                               f"OpenCV {cv2.__version__} runs it wrongly")

    def __call__(self, x: np.ndarray, pictures: list) -> float:
        if len(x) != STEPS or len(pictures) != STEPS:
            raise ValueError("window has the wrong length")
        self.net.setInput(clip_input(pictures))
        video = float(self.net.forward().reshape(-1)[BITE])
        w = self.motion_weight
        return w * float(motion_scores(x, self.nets)[BITE]) + (1 - w) * video


def load_judge(folder: Path) -> Judge:
    return Judge(folder)
