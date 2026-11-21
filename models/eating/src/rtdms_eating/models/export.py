"""Export a training checkpoint and verify its ONNX logits on CPU."""

import hashlib
import json
from datetime import UTC, datetime
from pathlib import Path
from tempfile import TemporaryDirectory

import cv2
import numpy as np
import onnx
import onnxruntime as ort
import torch

from rtdms_eating import CLASSES
from rtdms_eating.datasets.preprocessing import normalize
from rtdms_eating.inference.predictor import INPUT_NAME, INPUT_SIZE, OUTPUT_NAME
from rtdms_eating.models.mobilenet import FrameWithFeatures, build_model
from rtdms_eating.windows import FEATURE_DIM, FEATURE_NAME

OPSET = 17
PARITY_ATOL = 1e-4


def export_model(
    checkpoint: Path,
    out: Path,
    *,
    dynamic_batch: bool = False,
    with_features: bool = False,
    samples: int = 8,
    crops: tuple[Path, ...] = (),
) -> dict:
    if samples < 1 or out.suffix != ".onnx":
        raise ValueError("Expected positive parity sample count and an .onnx output")
    if out.resolve() == checkpoint.resolve():
        raise ValueError("Output must differ from the checkpoint")
    with checkpoint.open("rb") as stream:
        sha256 = hashlib.file_digest(stream, "sha256").hexdigest()
        stream.seek(0)
        state = torch.load(stream, map_location="cpu", weights_only=True)
    if tuple(state["labels"]) != CLASSES:
        raise ValueError(f"{checkpoint}: unexpected class order")
    cfg = state["config"]
    if cfg["image_size"] != INPUT_SIZE:
        raise ValueError(f"{checkpoint}: expected {INPUT_SIZE}x{INPUT_SIZE} training crops")
    mean, std = tuple(cfg["mean"]), tuple(cfg["std"])
    model = build_model(len(CLASSES), pretrained=False, dropout=cfg["dropout"])
    model.load_state_dict(state["model"])
    output_names = [OUTPUT_NAME]
    if with_features:
        model = FrameWithFeatures(model)
        output_names.append(FEATURE_NAME)
    model.eval()
    out.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out.parent) as directory:
        staged = Path(directory) / out.name
        # The legacy exporter produces the opset-17 MobileNetV3 graph directly.
        axes = (
            {name: {0: "batch"} for name in [INPUT_NAME, *output_names]} if dynamic_batch else None
        )
        previous_threads = torch.get_num_threads()
        torch.set_num_threads(1)
        try:
            with torch.no_grad():
                torch.onnx.export(
                    model,
                    torch.zeros((1, 3, INPUT_SIZE, INPUT_SIZE), dtype=torch.float32),
                    str(staged),
                    input_names=[INPUT_NAME],
                    output_names=output_names,
                    opset_version=OPSET,
                    dynamic_axes=axes,
                    dynamo=False,
                    do_constant_folding=True,
                )
            onnx.checker.check_model(str(staged))
            options = ort.SessionOptions()
            options.intra_op_num_threads = options.inter_op_num_threads = 1
            session = ort.InferenceSession(
                str(staged), sess_options=options, providers=["CPUExecutionProvider"]
            )
            rng = np.random.default_rng(42)
            worst = worst_features = 0.0
            matching = 0
            for i in range(len(crops) if crops else samples):
                if crops:
                    image = cv2.imread(str(crops[i]), cv2.IMREAD_GRAYSCALE)
                    if image is None or image.shape != (INPUT_SIZE, INPUT_SIZE):
                        raise ValueError(f"{crops[i]}: expected a readable 224x224 crop")
                else:
                    image = rng.integers(0, 256, (INPUT_SIZE, INPUT_SIZE), dtype=np.uint8)
                batch = normalize(image, mean, std)[None]
                with torch.inference_mode():
                    reference = model(torch.from_numpy(batch))
                outputs = session.run(output_names, {INPUT_NAME: batch})
                if with_features:
                    reference, pooled = reference
                    feature_diff = float(np.max(np.abs(pooled.numpy() - outputs[1])))
                    if not np.isfinite(feature_diff):
                        raise ValueError(f"Non-finite pooled features on parity sample {i + 1}")
                    worst_features = max(worst_features, feature_diff)
                expected, actual = reference.numpy(), outputs[0]
                diff = float(np.max(np.abs(expected - actual)))
                if not np.isfinite(diff):
                    raise ValueError(f"Non-finite logits on parity sample {i + 1}")
                worst = max(worst, diff)
                matching += int(expected.argmax() == actual.argmax())
            del session
        finally:
            torch.set_num_threads(previous_threads)
        count = len(crops) if crops else samples
        if worst > PARITY_ATOL or matching != count:
            raise ValueError(
                f"ONNX parity failed: max abs error {worst:.6g}, argmax {matching}/{count}"
            )
        if worst_features > PARITY_ATOL:
            raise ValueError(f"ONNX feature parity failed: max abs error {worst_features:.6g}")
        metadata = {
            "classes": list(CLASSES),
            "input_name": INPUT_NAME,
            "input_size": INPUT_SIZE,
            "input_shape": [None if dynamic_batch else 1, 3, INPUT_SIZE, INPUT_SIZE],
            "mean": mean,
            "std": std,
            "roi_expectations": (
                "Grayscale driver ROI using camera geometry and drive side; full-frame ablation "
                "uses letterboxing. Resize and normalize before inference."
            ),
            "output": OUTPUT_NAME,
            "source_checkpoint_sha256": sha256,
            "export_time_utc": datetime.now(UTC).isoformat(),
            "opset": OPSET,
            "parity": {
                "samples": count,
                "source": "crops" if crops else "seeded_random_grayscale",
                "max_abs_logit_diff": worst,
                "matching_argmax": matching,
            },
        }
        if with_features:
            metadata.update(feature_output=FEATURE_NAME, feature_dim=FEATURE_DIM)
            metadata["parity"]["max_abs_feature_diff"] = worst_features
        sidecar = staged.with_suffix(".json")
        sidecar.write_text(json.dumps(metadata, indent=2) + "\n", encoding="utf-8")
        staged.replace(out)
        sidecar.replace(out.with_suffix(".json"))
    return metadata
