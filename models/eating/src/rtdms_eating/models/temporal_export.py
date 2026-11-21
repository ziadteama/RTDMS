"""Export and verify a fixed-window temporal head on CPU."""

import json
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
import onnx
import onnxruntime as ort
import torch

from rtdms_eating import CLASSES
from rtdms_eating.inference.predictor import OUTPUT_NAME
from rtdms_eating.models.export import OPSET, PARITY_ATOL
from rtdms_eating.models.temporal_model import TemporalHead
from rtdms_eating.windows import FEATURE_DIM, FEATURE_NAME, WindowSpec


@torch.no_grad()
def export_temporal(checkpoint: Path, out: Path, *, samples: int = 8) -> dict:
    if samples < 1 or out.suffix != ".onnx" or out.resolve() == checkpoint.resolve():
        raise ValueError("Expected a distinct .onnx output and positive parity sample count")
    state = torch.load(checkpoint, map_location="cpu", weights_only=True)
    metadata = dict(state["metadata"])
    spec = WindowSpec(metadata["T"], metadata["step_s"])
    if metadata["feature_dim"] != FEATURE_DIM or tuple(metadata["classes"]) != CLASSES:
        raise ValueError("Unexpected temporal checkpoint signature")
    model = TemporalHead().eval()
    model.load_state_dict(state["model"])
    shape = (1, spec.T, FEATURE_DIM)
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        staged = Path(directory) / out.name
        torch.onnx.export(
            model,
            torch.zeros(shape),
            str(staged),
            input_names=[FEATURE_NAME],
            output_names=[OUTPUT_NAME],
            opset_version=OPSET,
            dynamo=False,
        )
        onnx.checker.check_model(str(staged))
        options = ort.SessionOptions()
        options.intra_op_num_threads = options.inter_op_num_threads = 1
        session = ort.InferenceSession(
            str(staged), sess_options=options, providers=["CPUExecutionProvider"]
        )
        rng = np.random.default_rng(42)
        worst = 0.0
        for _ in range(samples):
            features = rng.standard_normal(shape, dtype=np.float32)
            expected = model(torch.from_numpy(features)).numpy()
            (actual,) = session.run([OUTPUT_NAME], {FEATURE_NAME: features})
            diff = float(np.max(np.abs(expected - actual)))
            if not np.isfinite(diff) or diff > PARITY_ATOL:
                raise ValueError(f"Temporal ONNX parity failed: max abs logit error {diff:.6g}")
            worst = max(worst, diff)
        del session
        metadata["parity"] = {"samples": samples, "max_abs_logit_diff": worst}
        sidecar = staged.with_suffix(".json")
        sidecar.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        staged.replace(out)
        sidecar.replace(out.with_suffix(".json"))
    return metadata
