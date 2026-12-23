"""Synthetic night-fold fit: decode, splits, export parity. No training and no real clips."""

import hashlib
import json
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np
import onnxruntime as ort
import pytest
import torch
from torch import nn

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_night_fit as fit  # noqa: E402


def paint(value):
    image = np.zeros((48, 64), np.uint16)
    image[:, :32] = np.uint16((value << 8) | 7)
    image[:, 32:] = np.uint16(((value // 5) << 8) | 3)
    image[10, 10] = np.uint16(255 << 8)
    return image


def manual(image):
    grey = cv2.medianBlur((image >> 8).astype(np.uint8), 3)
    small = cv2.resize(grey, (256, 192), interpolation=cv2.INTER_AREA)
    lut = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)
    return lut[small]


def row(driver, action, frame, crc=1):
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    return {"driver": driver, "action": action, "frame": frame, "name": name, "crc": crc}


def full_rows():
    return [row(d, a, 1) for d in range(1, 20) for a in range(1, 17)]


def install(tmp_path, monkeypatch, rows):
    extra = tmp_path / "extra"
    (extra / "3mdad-ir2").mkdir(parents=True, exist_ok=True)
    (extra / "night-six.json").write_text(json.dumps(rows), encoding="utf-8")
    monkeypatch.setattr(fit, "BASE", tmp_path)
    monkeypatch.setattr(fit, "DEST", tmp_path / "out" / "night-dev" / "fit-v1")


def grid():
    drivers, labels = [], []
    for driver in range(1, 20):
        for action in range(1, 17):
            drivers.append(driver)
            labels.append(action - 1)
    images = np.zeros((len(drivers), 8, 8), np.uint8)
    images[:, 0, 0] = np.asarray(drivers, np.uint8)
    return images, np.asarray(labels, np.int64), np.asarray(drivers, np.int64)


class Head(nn.Module):
    def __init__(self):
        super().__init__()
        self.proj = nn.Conv2d(1, 16, 1)

    def forward(self, x):
        return self.proj(x).mean(dim=(2, 3))


def test_lut_and_decode_keep_high_byte_and_left_side(tmp_path, monkeypatch):
    lut = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)
    assert np.array_equal(fit.LUT, lut)
    monkeypatch.setattr(fit, "BASE", tmp_path)
    folder = tmp_path / "extra" / "3mdad-ir2"
    folder.mkdir(parents=True)
    image = paint(80)
    path = folder / "IR2_SUB1ACT1F1.tiff"
    assert cv2.imwrite(str(path), image)
    crc = zlib.crc32(path.read_bytes())
    got = fit.decode(path.name, crc)
    assert np.array_equal(got, manual(image))
    assert got.shape == (192, 256)
    assert got[:, 0].mean() > got[:, -1].mean()
    with pytest.raises(ValueError, match="crc"):
        fit.decode(path.name, (crc + 1) & 0xFFFFFFFF)
    path.write_bytes(b"not-a-tiff")
    with pytest.raises(ValueError, match="image"):
        fit.decode(path.name, zlib.crc32(path.read_bytes()))


def test_manifest_rejects_bad_rows(tmp_path, monkeypatch):
    rows = full_rows()
    rows.insert(1, row(1, 1, 7))
    install(tmp_path, monkeypatch, rows)
    assert len(fit.manifest()[1, 1]) == 2

    swapped = full_rows()
    swapped[0], swapped[1] = swapped[1], swapped[0]
    install(tmp_path, monkeypatch, swapped)
    with pytest.raises(ValueError, match="unsorted"):
        fit.manifest()

    gap = full_rows()
    gap[0]["frame"] = 13
    gap[0]["name"] = "IR2_SUB1ACT1F13.tiff"
    install(tmp_path, monkeypatch, gap)
    with pytest.raises(ValueError, match="frames"):
        fit.manifest()

    short = full_rows()[:-16]
    install(tmp_path, monkeypatch, short)
    with pytest.raises(ValueError, match="groups"):
        fit.manifest()

    bad = full_rows()
    bad[0]["driver"] = True
    install(tmp_path, monkeypatch, bad)
    with pytest.raises(ValueError, match="driver"):
        fit.manifest()


def test_load_maps_actions_without_reading_pixels(tmp_path, monkeypatch):
    install(tmp_path, monkeypatch, full_rows())
    monkeypatch.setattr(fit, "decode", lambda name, crc: np.zeros((192, 256), np.uint8))
    images, labels, drivers = fit.load()
    assert images.shape == (19 * 16, 192, 256)
    assert labels[:16].tolist() == list(range(16))
    assert drivers[0] == 1 and drivers[-1] == 19
    assert set(labels.tolist()) == set(range(16))


def test_split_and_weights_fail_closed():
    drivers = np.repeat(np.arange(1, 20), 2)
    _train, hold, train_ids, hold_ids = fit.split(drivers, 4)
    assert hold_ids == [5, 10, 15]
    assert train_ids == [d for d in range(1, 20) if d not in (5, 10, 15)]
    assert set(drivers[hold].tolist()) == {5, 10, 15}
    with pytest.raises(ValueError, match="split"):
        fit.split(np.array([1, 2, 3]), 0)
    with pytest.raises(ValueError, match="fold"):
        fit.chosen(5)
    with pytest.raises(ValueError, match="fold"):
        fit.chosen(True)
    assert fit.chosen(None) == [0, 1, 2, 3, 4]
    y = torch.arange(16).repeat(2)
    counts = torch.bincount(y, minlength=16).float()
    assert torch.allclose(fit.class_weights(y), (len(y) / counts).sqrt())
    with pytest.raises(ValueError, match="class"):
        fit.class_weights(torch.arange(15))


def test_train_calls_fresh_head_and_existing_epoch(monkeypatch):
    class Net(nn.Module):
        def __init__(self):
            super().__init__()
            self.features = nn.Sequential(nn.Conv2d(1, 1, 1))
            self.classifier = nn.Sequential(nn.Linear(4, 8))

        def cuda(self):
            return self

        def to(self, *args, **kwargs):
            return self

    seeds, calls = [], []

    def fake_build(flag):
        assert flag is True
        return Net()

    def fake_epoch(net, opt, _scaler, _x, y, weights):
        calls.append(net.classifier[-1].out_features)
        assert isinstance(net.classifier[-1], nn.Linear)
        assert tuple(weights.shape) == (16,)
        assert y.shape == (16,)
        assert opt.param_groups[0]["lr"] == 0.00035
        assert opt.param_groups[1]["lr"] == 0.001
        assert opt.param_groups[0]["weight_decay"] == 0.01
        return 0.2

    monkeypatch.setattr(fit, "build", fake_build)
    monkeypatch.setattr(fit, "epoch", fake_epoch)
    monkeypatch.setattr(torch.Tensor, "cuda", lambda self, *args, **kwargs: self)
    monkeypatch.setattr(torch, "manual_seed", lambda seed: seeds.append(seed))
    images = np.zeros((16, 8, 8), np.uint8)
    fit.train(images, np.arange(16))
    assert calls == [16] * 6
    assert seeds == [411, 411, 412, 413, 414, 415, 416]


def test_recipe_text_is_fixed_batch_and_training_only():
    text = Path(fit.__file__).read_text(encoding="utf-8")
    body = text.split('"""', 2)[-1]
    assert "build(True)" in body
    assert "epoch(" in body
    assert "nn.Linear(1024, CLASSES)" in body
    assert "dynamo=False" in body
    assert "opset_version=17" in body
    assert "dynamic_axes" not in body
    assert "::-1" not in body
    assert "predict" not in body
    assert "imwrite" not in body
    assert "CPUExecutionProvider" in body
    assert fit.EPOCHS == 6 and fit.SEED == 411 and fit.FOLDS == 5
    assert fit.PARITY == 0.001
    assert fit.DEST.parts[-2:] == ("night-dev", "fit-v1")


def test_bad_crc_and_missing_class_write_nothing(tmp_path, monkeypatch):
    rows = full_rows()
    install(tmp_path, monkeypatch, rows)
    path = tmp_path / "extra" / "3mdad-ir2" / rows[0]["name"]
    assert cv2.imwrite(str(path), paint(30))
    rows[0]["crc"] = (zlib.crc32(path.read_bytes()) + 1) & 0xFFFFFFFF
    (tmp_path / "extra" / "night-six.json").write_text(json.dumps(rows), encoding="utf-8")
    with pytest.raises(ValueError, match="crc"):
        fit.run(0)
    assert not (tmp_path / "out").exists()

    images, labels, drivers = grid()
    labels = labels.copy()
    labels[labels == 15] = 0
    monkeypatch.setattr(fit, "load", lambda: (images, labels, drivers))

    def fail(*_args, **_kwargs):
        raise AssertionError("trained")

    monkeypatch.setattr(fit, "train", fail)
    with pytest.raises(ValueError, match="class"):
        fit.run(0)


def test_run_saves_training_fold_before_the_next(tmp_path, monkeypatch):
    images, labels, drivers = grid()
    monkeypatch.setattr(fit, "load", lambda: (images, labels, drivers))
    monkeypatch.setattr(fit, "DEST", tmp_path)
    monkeypatch.setattr(fit, "chosen", lambda _fold: [0, 1])
    seen = []

    def fake_train(x, y):
        seen.append((x.copy(), y.copy()))
        return Head()

    monkeypatch.setattr(fit, "train", fake_train)
    marks = []
    real = fit.publish

    def wrapped(net, batch, fold, train_ids, hold_ids):
        onnx_ready = (tmp_path / "fold-0.onnx").exists()
        json_ready = (tmp_path / "fold-0.json").exists()
        marks.append((fold, onnx_ready, json_ready))
        return real(net, batch, fold, train_ids, hold_ids)

    monkeypatch.setattr(fit, "publish", wrapped)
    fit.run(None)
    train_idx, _hold, train_ids, hold_ids = fit.split(drivers, 0)
    assert np.array_equal(seen[0][0], images[train_idx])
    assert np.array_equal(seen[0][1], labels[train_idx])
    assert set(np.unique(seen[0][0][:, 0, 0]).tolist()).isdisjoint(hold_ids)
    assert marks[0] == (0, False, False)
    assert marks[1] == (1, True, True)
    report = json.loads((tmp_path / "fold-0.json").read_text(encoding="utf-8"))
    assert report["train_drivers"] == train_ids
    assert report["heldout_drivers"] == hold_ids
    assert report["train_sha256"] == fit.ids_sha(train_ids)
    assert report["heldout_sha256"] == fit.ids_sha(hold_ids)
    assert report["logit_error"] <= 0.001
    assert hashlib.sha256((tmp_path / "fold-0.onnx").read_bytes()).hexdigest() == report["sha256"]
    session = ort.InferenceSession(
        str(tmp_path / "fold-0.onnx"), providers=["CPUExecutionProvider"]
    )
    assert session.get_inputs()[0].shape == [1, 1, 8, 8]
    assert session.get_inputs()[0].type == "tensor(float)"
    assert session.get_outputs()[0].shape == [1, 16]
    assert not list(tmp_path.glob("*.part"))
    assert not list(tmp_path.glob("*.tiff"))
    assert not (tmp_path / "fold-2.onnx").exists()


def test_publish_rejects_drift(tmp_path, monkeypatch):
    monkeypatch.setattr(fit, "DEST", tmp_path)
    images = np.zeros((2, 8, 8), np.uint8)
    real = ort.InferenceSession

    def shifted(path, options, providers):
        session = real(path, options, providers)
        original = session.run

        def run(names, feeds):
            out = original(names, feeds)
            out[0] = out[0] + np.float32(0.01)
            return out

        session.run = run
        return session

    monkeypatch.setattr(fit.ort, "InferenceSession", shifted)
    with pytest.raises(ValueError, match="export mismatch"):
        fit.publish(Head(), images, 0, [1, 2], [3])
    assert not (tmp_path / "fold-0.onnx").exists()
    assert not (tmp_path / "fold-0.json").exists()
    assert not list(tmp_path.glob("*.part"))


def test_cli_fold_and_bad_fold_skips_load(monkeypatch):
    seen = {}

    def fake_run(fold=None):
        seen["fold"] = fold

    monkeypatch.setattr(fit, "run", fake_run)
    monkeypatch.setattr(sys, "argv", ["texting_night_fit.py", "--fold", "2"])
    fit.main()
    assert seen["fold"] == 2
    monkeypatch.setattr(sys, "argv", ["texting_night_fit.py"])
    fit.main()
    assert seen["fold"] is None


def test_bad_fold_does_not_load(monkeypatch):
    def boom():
        raise AssertionError("load")

    monkeypatch.setattr(fit, "load", boom)
    with pytest.raises(ValueError, match="fold"):
        fit.run(7)
