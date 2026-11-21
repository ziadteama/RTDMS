import csv
import json

import cv2
import numpy as np
import onnx
import pytest
import torch
import yaml

from rtdms_eating import CLASSES
from rtdms_eating.inference.temporal_filter import FilterParams
from rtdms_eating.inference.temporal_predictor import TemporalPredictor
from rtdms_eating.models.export import export_model
from rtdms_eating.models.temporal_export import export_temporal
from rtdms_eating.models.temporal_model import TemporalHead
from rtdms_eating.training.evaluate import DUMP_FIELDS, PROB_FIELDS
from rtdms_eating.training.events import load_probs, replay
from rtdms_eating.training.features import FeatureCache, extract_features
from rtdms_eating.training.temporal_probs import dump_temporal_probs
from rtdms_eating.training.temporal_train import train_temporal
from rtdms_eating.windows import FEATURE_DIM, WindowSpec


def test_extract_features_keeps_manifest_order_and_logits(tmp_path, export_checkpoint):
    manifest = tmp_path / "stream.csv"
    manifest.write_text(
        "path,label,t_s\nbright.jpg,UNLABELLED,0\ndark.jpg,NORMAL,0.1\n", encoding="utf-8"
    )
    for name, brightness in (("bright.jpg", 190), ("dark.jpg", 30)):
        assert cv2.imwrite(str(tmp_path / name), np.full((224, 224), brightness, dtype=np.uint8))
    previous_threads = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        out = extract_features(
            export_checkpoint, manifest, tmp_path / "cache", workers=0, device="cpu"
        )
    finally:
        torch.set_num_threads(previous_threads)
    cache = FeatureCache(out)
    assert [row["path"] for row in cache.rows] == ["bright.jpg", "dark.jpg"]
    assert cache.features.dtype == np.float16
    assert cache.features.shape == (2, FEATURE_DIM)
    assert np.isfinite(cache.features).all()
    logits = np.load(out / "logits.npy")
    assert logits.shape == (2, 3) and logits.dtype == np.float32
    assert np.isfinite(logits).all()


def test_temporal_head_shape_and_size():
    head = TemporalHead()
    assert head(torch.zeros(2, 16, FEATURE_DIM)).shape == (2, 3)
    assert sum(parameter.numel() for parameter in head.parameters()) < 300_000


def test_nearest_time_sampling_and_gaps():
    spec = WindowSpec(4, 0.2)
    irregular = np.array([0.0, 0.08, 0.17, 0.37, 0.43, 0.6])
    assert spec.indices(irregular, 0.6).tolist() == [0, 2, 3, 5]
    assert spec.indices(irregular[[0, 1, 2, 5]], 0.6) is None
    assert spec.indices(irregular, 0.55) is None
    for fps in (10, 30):
        times = np.arange(fps + 1) / fps
        np.testing.assert_allclose(times[spec.indices(times, 1.0)], [0.4, 0.6, 0.8, 1.0])


def _feature_cache(path, split, groups, *, fps=5):
    path.mkdir(parents=True)
    rows = []
    for video, label, n in groups:
        for i in range(n):
            rows.append(
                {
                    "row": len(rows),
                    "path": "unused.jpg",
                    "source": "syndd",
                    "driver": split,
                    "split": split,
                    "video": video,
                    "segment_id": f"{video}_0",
                    "t_s": i / fps,
                    "label": label,
                }
            )
    rng = np.random.default_rng(70)
    values = rng.standard_normal((len(rows), FEATURE_DIM), dtype=np.float32)
    np.save(path / "features.npy", values.astype(np.float16))
    np.save(path / "logits.npy", np.tile(np.array([2, 0, -1], dtype=np.float32), (len(rows), 1)))
    with (path / "index.csv").open("w", newline="", encoding="utf-8") as file:
        writer = csv.DictWriter(file, fieldnames=list(rows[0]))
        writer.writeheader()
        writer.writerows(rows)
    (path / "metadata.json").write_text(
        json.dumps({"frame_checkpoint_sha256": "synthetic"}), encoding="utf-8"
    )
    return path


@pytest.fixture
def head_checkpoint(tmp_path):
    path = tmp_path / "head.pt"
    torch.save(
        {
            "model": TemporalHead().state_dict(),
            "metadata": {
                "frame_checkpoint_sha256": "synthetic",
                "T": 4,
                "step_s": 0.2,
                "feature_dim": FEATURE_DIM,
                "classes": list(CLASSES),
            },
        },
        path,
    )
    return path


def test_training_smoke_and_resume(tmp_path):
    groups = [(str(i), name, 9) for i, name in enumerate(CLASSES)]
    _feature_cache(tmp_path / "features" / "frames_train", "train", groups)
    _feature_cache(tmp_path / "features" / "frames_val", "val", groups, fps=10)
    cfg = {
        "features_root": "features",
        "out_dir": "out",
        "T": 4,
        "step_s": 0.2,
        "stride_s": 0.4,
        "batch_size": 8,
        "lr": 0.001,
        "weight_decay": 0.0001,
        "epochs": 1,
        "patience": 8,
        "seed": 42,
    }
    config = tmp_path / "temporal.yaml"
    config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
    previous_threads = torch.get_num_threads()
    torch.set_num_threads(1)
    try:
        out = train_temporal(config, device="cpu")
        cfg["epochs"] = 2
        config.write_text(yaml.safe_dump(cfg), encoding="utf-8")
        train_temporal(config, resume=out / "last.pt", device="cpu")
    finally:
        torch.set_num_threads(previous_threads)
    assert (out / "best.pt").is_file()
    with (out / "history.csv").open(newline="", encoding="utf-8") as file:
        assert [row["epoch"] for row in csv.DictReader(file)] == ["1", "2"]
    state = torch.load(out / "last.pt", weights_only=True)
    assert state["metadata"]["frame_checkpoint_sha256"] == "synthetic"
    assert state["epoch"] == 2


def test_probability_dump_schema_and_missing_evidence(tmp_path, head_checkpoint):
    groups = [("a", "UNLABELLED", 9), ("b", "NORMAL", 8)]
    cache = _feature_cache(tmp_path / "cache", "val", groups, fps=10)
    outputs = {}
    for mode in ("frame", "temporal", "mean"):
        output = dump_temporal_probs(
            cache, tmp_path / f"{mode}.csv", head_checkpoint, fuse=mode, device="cpu"
        )
        with output.open(newline="", encoding="utf-8") as file:
            reader = csv.DictReader(file)
            assert reader.fieldnames == DUMP_FIELDS
            outputs[mode] = [
                [float(row[key]) if row[key] else None for key in PROB_FIELDS] for row in reader
            ]
    assert outputs["temporal"][0] == outputs["temporal"][9] == [None] * 3
    assert outputs["mean"][5] == [None] * 3
    assert outputs["mean"][6] == pytest.approx(
        (np.array(outputs["temporal"][6]) + outputs["frame"][6]) / 2
    )
    stream = load_probs(tmp_path / "temporal.csv", "val")[("val", "a")]
    assert stream.frames[0] == (0, None)
    assert stream.frames[6][1] is not None
    _, uncertain = replay(stream, FilterParams(warmup_s=0, uncertain_max_p=0))
    assert uncertain >= 0.6


def test_temporal_onnx_parity_and_history(tmp_path, head_checkpoint):
    out = tmp_path / "head.onnx"
    metadata = export_temporal(head_checkpoint, out, samples=2)
    assert metadata["parity"]["max_abs_logit_diff"] <= 1e-4
    predictor = TemporalPredictor(out)
    feature = np.ones(FEATURE_DIM, dtype=np.float32)
    for i in range(6):
        assert predictor.update(i / 10, feature) is None
    assert predictor.update(0.6, feature).sum() == pytest.approx(1)
    for i in range(7, 25):
        assert predictor.update(i / 10, feature) is not None
    assert len(predictor.buffer) <= 9
    assert predictor.update(4.0, feature) is None
    assert len(predictor.buffer) == 1


def test_frame_export_with_features(tmp_path, export_checkpoint):
    out = tmp_path / "frame.onnx"
    metadata = export_model(export_checkpoint, out, with_features=True, samples=3)
    assert [node.name for node in onnx.load(out).graph.output] == ["logits", "features"]
    assert metadata["feature_dim"] == FEATURE_DIM
    assert metadata["parity"]["max_abs_feature_diff"] <= 1e-4
