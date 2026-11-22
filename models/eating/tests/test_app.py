import json
from dataclasses import replace
from pathlib import Path
from threading import Event
from time import perf_counter

import numpy as np
import onnx
import pytest
from onnx import TensorProto, helper, numpy_helper

from rtdms_eating import CLASSES, STATES
from rtdms_eating.config import TemporalModelConfig, load_camera_config, load_inference_config
from rtdms_eating.inference import app, camera_base
from rtdms_eating.inference.app import AppConfig, run
from rtdms_eating.inference.camera_base import Frame, SyntheticCamera
from rtdms_eating.inference.camera_latest import LatestFrameCamera
from rtdms_eating.inference.predictor import OnnxPredictor
from rtdms_eating.inference.temporal_filter import TemporalFilter
from rtdms_eating.windows import FEATURE_DIM

ROOT = Path(__file__).resolve().parents[1]


def _config() -> AppConfig:
    return AppConfig(
        load_camera_config(ROOT / "configs/camera.yaml"),
        replace(
            load_inference_config(ROOT / "configs/inference.yaml"),
            temporal_model=TemporalModelConfig(),
        ),
        "Synthetic frames",
    )


def _records(path):
    return [json.loads(line) for line in path.read_text().splitlines()]


def test_headless_synthetic(tmp_path, exported_model):
    cfg = _config()
    inference = replace(cfg.inference, model_path=exported_model, intra_op_threads=1)
    cfg = replace(cfg, inference=inference)
    camera = SyntheticCamera(320, 240, fps=cfg.camera.fps)
    path = tmp_path / "app.jsonl"
    run(
        camera,
        OnnxPredictor.from_config(inference),
        TemporalFilter(inference.temporal),
        cfg,
        False,
        path,
        max_seconds=1,
        status_every_s=0.3,
    )
    assert not camera.is_connected
    status = [row for row in _records(path) if row["type"] == "status"]
    assert status and all(row["state"] in STATES for row in status)
    fields = ("loop_fps", "inference_fps", "latency_p50_ms", "latency_p90_ms", "model_ms")
    assert any(
        all(isinstance(row[key], (int, float)) and row[key] > 0 for key in fields) for row in status
    )
    assert all(row["dropped_frames"] == 0 for row in status)


class BlackCamera(SyntheticCamera):
    def read(self) -> Frame | None:
        frame = super().read()
        if frame is not None:
            frame.image.fill(0)
        return frame


class OneFrameCamera(SyntheticCamera):
    delivered = False

    def read(self) -> Frame | None:
        if self.delivered:
            return None
        self.delivered = True
        return super().read()


class NormalPredictor:
    def predict(self, _tensor):
        return np.array([1.0, 0.0, 0.0]), 1.0


def test_bad_quality_skips_prediction(tmp_path):
    class UnusedPredictor:
        def predict(self, _tensor):
            raise AssertionError("bad frames must skip inference")

    cfg = _config()
    path = tmp_path / "black.jsonl"
    run(
        BlackCamera(80, 60),
        UnusedPredictor(),
        TemporalFilter(),
        cfg,
        False,
        path,
        max_seconds=0.12,
        status_every_s=0.05,
    )
    rows = _records(path)
    assert rows and all(row["type"] == "status" and row["state"] == "UNCERTAIN" for row in rows)
    assert all(row["inference_fps"] is None for row in rows)


def test_stalled_input_transitions_to_uncertain(tmp_path):
    cfg = _config()
    params = replace(cfg.inference.temporal, warmup_s=0, stale_s=0.15)
    path = tmp_path / "stale.jsonl"
    camera = OneFrameCamera(80, 60)
    run(
        camera,
        NormalPredictor(),
        TemporalFilter(params),
        cfg,
        False,
        path,
        max_seconds=0.4,
        status_every_s=0.1,
    )
    rows = _records(path)
    transitions = [row for row in rows if row["type"] == "transition"]
    assert [(row["from_state"], row["to_state"]) for row in transitions] == [
        ("UNCERTAIN", "NORMAL"),
        ("NORMAL", "UNCERTAIN"),
    ]
    assert transitions[-1]["t"] - transitions[0]["t"] >= params.stale_s
    assert rows[-1]["state"] == "UNCERTAIN" and rows[-1]["unchanged_reads"] > 0
    assert not camera.is_connected


def test_pipeline_consumes_only_latest_pending_frame(tmp_path):
    ready = Event()
    gray = np.tile(np.arange(80, dtype=np.uint8) * 3, (60, 1))

    class BurstCamera(LatestFrameCamera):
        def start(self) -> None:
            super().start()
            assert ready.wait(2)

        def _capture_frames(self) -> None:
            for index in range(50):
                self._publish(Frame(gray, perf_counter(), index, capture_latency_ms=10.0))
            ready.set()
            self._done.wait()

    class CountingPredictor(NormalPredictor):
        calls = 0

        def predict(self, tensor):
            self.calls += 1
            return super().predict(tensor)

    cfg = _config()
    path = tmp_path / "burst.jsonl"
    camera, predictor = BurstCamera(), CountingPredictor()
    run(camera, predictor, TemporalFilter(), cfg, False, path, max_seconds=0.15)
    status = _records(path)[-1]
    assert predictor.calls == 1
    assert status["dropped_frames"] == 49
    assert status["capture_latency_ms"] == 10.0
    assert status["host_latency_ms"] > 0
    assert status["latency_ms"] == pytest.approx(
        status["capture_latency_ms"] + status["host_latency_ms"]
    )
    assert status["latency_p50_ms"] == pytest.approx(status["latency_ms"])
    assert camera.read() is None and not camera.is_connected


def _constant_model(path, input_name, input_shape, outputs):
    output_nodes = [
        helper.make_tensor_value_info(name, TensorProto.FLOAT, list(value.shape))
        for name, value in outputs.items()
    ]
    graph = helper.make_graph(
        [],
        "constant-test-model",
        [helper.make_tensor_value_info(input_name, TensorProto.FLOAT, input_shape)],
        output_nodes,
        initializer=[numpy_helper.from_array(value, name) for name, value in outputs.items()],
    )
    model = helper.make_model(graph, opset_imports=[helper.make_opsetid("", 17)], ir_version=8)
    onnx.save(model, path)


@pytest.mark.parametrize("fusion", ["temporal", "mean"])
def test_headless_temporal_synthetic(tmp_path, monkeypatch, fusion):
    frame_path, head_path = tmp_path / "frame.onnx", tmp_path / "head.onnx"
    logits = np.asarray([[8, 0, 0]], dtype=np.float32)
    _constant_model(
        frame_path,
        "input",
        [1, 3, 224, 224],
        {
            "logits": logits,
            "features": np.zeros((1, FEATURE_DIM), dtype=np.float32),
        },
    )
    _constant_model(head_path, "features", [1, 3, FEATURE_DIM], {"logits": logits})
    head_path.with_suffix(".json").write_text(
        json.dumps(
            {
                "T": 3,
                "step_s": 0.04,
                "feature_dim": FEATURE_DIM,
                "classes": list(CLASSES),
            }
        ),
        encoding="utf-8",
    )
    clock = 0.0

    def advance(seconds):
        nonlocal clock
        clock += seconds

    monkeypatch.setattr(app, "perf_counter", lambda: clock)
    monkeypatch.setattr(camera_base, "perf_counter", lambda: clock)
    monkeypatch.setattr(app, "sleep", advance)
    cfg = _config()
    inference = replace(
        cfg.inference,
        model_path=frame_path,
        intra_op_threads=1,
        temporal_model=TemporalModelConfig(True, head_path, fusion),
    )
    cfg = replace(cfg, inference=inference)
    path = tmp_path / "temporal.jsonl"
    temporal_filter = TemporalFilter(replace(inference.temporal, warmup_s=0))
    run(
        SyntheticCamera(80, 60, fps=50),
        OnnxPredictor.from_config(inference),
        temporal_filter,
        cfg,
        False,
        path,
        max_seconds=0.3,
        status_every_s=0.1,
    )
    transitions = [row for row in _records(path) if row["type"] == "transition"]
    assert [(row["from_state"], row["to_state"]) for row in transitions] == [
        ("UNCERTAIN", "NORMAL"),
    ]
    assert transitions[0]["t"] >= 0.08
