"""Run the exported classifier on CPU and convert logits to probabilities."""

import json
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort

from rtdms_eating import CLASSES
from rtdms_eating.config import InferenceConfig
from rtdms_eating.windows import FEATURE_DIM, FEATURE_NAME, softmax

INPUT_NAME = "input"
OUTPUT_NAME = "logits"
INPUT_SIZE = 224


def read_sidecar(model: Path) -> dict:
    return json.loads(model.with_suffix(".json").read_text(encoding="utf-8"))


class OnnxPredictor:
    def __init__(
        self,
        model_path: str | Path,
        threads: int,
        providers: tuple[str, ...] = ("CPUExecutionProvider",),
        inter_op: int = 1,
    ) -> None:
        path = Path(model_path)
        if not path.is_file():
            raise FileNotFoundError(f"ONNX model file not found: {path}")
        if threads < 1 or inter_op < 1:
            raise ValueError("Thread counts must be positive")
        self.metadata = read_sidecar(path) if path.with_suffix(".json").exists() else None
        self.classes = CLASSES
        if self.metadata is not None:
            self.classes = tuple(self.metadata.get("classes", ()))
            if self.classes != CLASSES:
                raise ValueError(f"{path}: unexpected class order {self.classes}")

        options = ort.SessionOptions()
        options.intra_op_num_threads = threads
        options.inter_op_num_threads = inter_op
        options.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL
        options.execution_mode = ort.ExecutionMode.ORT_SEQUENTIAL
        self.session = ort.InferenceSession(
            str(path), sess_options=options, providers=list(providers)
        )
        inputs = self.session.get_inputs()
        if len(inputs) != 1:
            raise ValueError(f"{path}: expected a single ONNX input")
        node = inputs[0]
        shape = node.shape
        if (
            node.name != INPUT_NAME
            or node.type != "tensor(float)"
            or len(shape) != 4
            or shape[1:] != [3, INPUT_SIZE, INPUT_SIZE]
            or (isinstance(shape[0], int) and shape[0] != 1)
        ):
            raise ValueError(f"{path}: expected float32 input shaped (batch, 3, 224, 224)")
        self.dynamic_batch = not isinstance(shape[0], int)
        if self.metadata is not None and (
            self.metadata.get("input_name") != node.name
            or self.metadata.get("input_size") != INPUT_SIZE
            or self.metadata.get("input_shape") != [None if self.dynamic_batch else 1, *shape[1:]]
        ):
            raise ValueError(f"{path}: sidecar input name or shape disagrees with ONNX")
        outputs = self.session.get_outputs()
        if len(outputs) not in (1, 2) or (
            outputs[0].name != OUTPUT_NAME
            or outputs[0].type != "tensor(float)"
            or len(outputs[0].shape) != 2
            or outputs[0].shape[1] != len(self.classes)
        ):
            raise ValueError(f"{path}: expected float32 logits for {self.classes}")
        self.has_features = len(outputs) == 2
        if self.has_features:
            features = outputs[1]
            if (
                features.name != FEATURE_NAME
                or features.type != "tensor(float)"
                or len(features.shape) != 2
                or features.shape[1] != FEATURE_DIM
            ):
                raise ValueError(f"{path}: expected float32 pooled features of width {FEATURE_DIM}")

    @classmethod
    def from_config(cls, config: InferenceConfig) -> "OnnxPredictor":
        predictor = cls(
            config.model_path,
            config.intra_op_threads,
            config.ort_providers,
            config.inter_op_threads,
        )
        predictor.validate_preprocessing(config)
        return predictor

    def validate_preprocessing(self, config: InferenceConfig) -> None:
        if config.input_size != INPUT_SIZE or (
            self.metadata is not None
            and (
                list(config.mean) != self.metadata["mean"]
                or list(config.std) != self.metadata["std"]
            )
        ):
            raise ValueError(
                "Inference config input size or normalization disagrees with the model"
            )

    def _run(self, batch: np.ndarray) -> tuple[np.ndarray, float]:
        feeds = {INPUT_NAME: np.ascontiguousarray(batch)}
        started = perf_counter()
        (logits,) = self.session.run([OUTPUT_NAME], feeds)
        return logits, (perf_counter() - started) * 1000

    def predict(self, chw_float32: np.ndarray) -> tuple[np.ndarray, float]:
        """Return a probability vector and ONNX Runtime call time in milliseconds."""
        if chw_float32.ndim != 3:
            raise ValueError("Expected one float32 CHW input")
        probs, elapsed = self.predict_batch(chw_float32[None])
        return probs[0], elapsed

    def predict_with_features(
        self, chw_float32: np.ndarray
    ) -> tuple[np.ndarray, np.ndarray, float]:
        if not self.has_features:
            raise ValueError("Frame model must be exported with --with-features")
        if chw_float32.dtype != np.float32 or chw_float32.shape != (3, INPUT_SIZE, INPUT_SIZE):
            raise ValueError("Expected one float32 CHW input")
        batch = np.ascontiguousarray(chw_float32[None])
        started = perf_counter()
        logits, features = self.session.run([OUTPUT_NAME, FEATURE_NAME], {INPUT_NAME: batch})
        return softmax(logits)[0], features[0], (perf_counter() - started) * 1000

    def predict_batch(self, nchw_float32: np.ndarray) -> tuple[np.ndarray, float]:
        """Return probabilities and total run time, looping for a batch-one export."""
        batch = nchw_float32
        if (
            batch.dtype != np.float32
            or batch.ndim != 4
            or batch.shape[1:] != (3, INPUT_SIZE, INPUT_SIZE)
            or not len(batch)
        ):
            raise ValueError("Expected a non-empty float32 batch shaped (N, 3, 224, 224)")
        if self.dynamic_batch or len(batch) == 1:
            logits, elapsed = self._run(batch)
        else:
            rows, times = zip(*(self._run(row[None]) for row in batch), strict=True)
            logits, elapsed = np.concatenate(rows), sum(times)
        return softmax(logits), elapsed
