"""Run a temporal ONNX head over a bounded history of frame features."""

from collections import deque
from math import isfinite
from pathlib import Path

import numpy as np
import onnxruntime as ort

from rtdms_eating import CLASSES
from rtdms_eating.inference.predictor import OUTPUT_NAME, read_sidecar
from rtdms_eating.windows import FEATURE_DIM, FEATURE_NAME, WindowSpec, softmax


class TemporalPredictor:
    def __init__(self, path: Path, threads: int = 1):
        self.metadata = read_sidecar(path)
        self.spec = WindowSpec(self.metadata["T"], self.metadata["step_s"])
        if (
            self.metadata["feature_dim"] != FEATURE_DIM
            or tuple(self.metadata["classes"]) != CLASSES
        ):
            raise ValueError("Unexpected temporal sidecar signature")
        opts = ort.SessionOptions()
        opts.intra_op_num_threads = threads
        opts.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(path), sess_options=opts, providers=["CPUExecutionProvider"]
        )
        inputs, outputs = self.session.get_inputs(), self.session.get_outputs()
        if len(inputs) != 1 or len(outputs) != 1:
            raise ValueError("Expected one temporal ONNX input and one output")
        node, logits = inputs[0], outputs[0]
        if (
            node.name != FEATURE_NAME
            or node.type != "tensor(float)"
            or node.shape != [1, self.spec.T, FEATURE_DIM]
            or logits.name != OUTPUT_NAME
            or logits.type != "tensor(float)"
            or len(logits.shape) != 2
            or logits.shape[1] != len(CLASSES)
            or (isinstance(logits.shape[0], int) and logits.shape[0] != 1)
        ):
            raise ValueError("Temporal ONNX input or output disagrees with its sidecar")
        self.buffer: deque[tuple[float, np.ndarray]] = deque()
        self._first: float | None = None
        self._last = float("-inf")

    def update(self, t: float, feature: np.ndarray | None) -> np.ndarray | None:
        if not isfinite(t) or t <= self._last:
            raise ValueError("Temporal feature timestamps must be finite and strictly increasing")
        self._last = t
        cutoff = t - self.spec.T * self.spec.step_s - 1e-6
        while self.buffer and self.buffer[0][0] < cutoff:
            self.buffer.popleft()
        if feature is None:
            return None
        if feature.shape != (FEATURE_DIM,) or feature.dtype != np.float32:
            raise ValueError("Expected one pooled float32 feature vector")
        if self._first is None:
            self._first = t
        self.buffer.append((t, feature.copy()))
        times = np.fromiter((stamp for stamp, _ in self.buffer), dtype=np.float64)
        indices = self.spec.indices(times, t, stream_start=self._first)
        if indices is None:
            return None
        history = list(self.buffer)
        batch = np.stack([history[index][1] for index in indices])[None]
        (logits,) = self.session.run([OUTPUT_NAME], {FEATURE_NAME: batch})
        return softmax(logits)[0]
