"""Synthetic dense night replay: 15 Hz masks, sampled scores, no artificial starts."""

import ast
import hashlib
import json
import sys
import zlib
from pathlib import Path

import cv2
import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root / "src"), str(root.parents[1] / "fusion/src")]
import texting_night_coverage as coverage  # noqa: E402
import texting_night_dense as dense  # noqa: E402
import texting_night_eval as night  # noqa: E402
import texting_relative  # noqa: E402
import texting_wide_masks  # noqa: E402


def imports():
    tree = ast.parse(Path(dense.__file__).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def paint(value):
    image = np.zeros((48, 64), np.uint16)
    image[:, :32] = np.uint16(value << 8)
    image[:, 32:] = np.uint16((value // 5) << 8)
    return image


def store(folder, driver, action, frame, value):
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    path = folder / name
    if not cv2.imwrite(str(path), paint(value)):
        raise RuntimeError("imwrite")
    crc = zlib.crc32(path.read_bytes())
    return {"driver": driver, "action": action, "frame": frame, "name": name, "crc": crc}


def write_fold(folder, fold):
    path = folder / f"fold-{fold}.onnx"
    path.write_bytes(f"fold-{fold}".encode())
    train = [driver for driver in range(1, 20) if (driver - 1) % 5 != fold]
    held = [driver for driver in range(1, 20) if (driver - 1) % 5 == fold]
    (folder / f"fold-{fold}.json").write_text(
        json.dumps(
            {
                "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
                "train_drivers": train,
                "heldout_drivers": held,
            }
        )
    )


class Net:
    def __init__(self, name):
        self.name = name
        self.calls = []

    def run(self, _unused, feeds):
        grey = feeds["grey"]
        if grey.shape != (1, 1, 192, 256):
            raise AssertionError(grey.shape)
        self.calls.append(float(grey.mean()))
        logits = np.zeros((1, 16), np.float32)
        logits[0, 4 if grey.mean() > 0 else 0] = 40
        return [logits]


class Mesh:
    def __init__(self, calls, closed):
        self.calls = calls
        self.closed = closed

    def process(self, image, stamp):
        self.calls.append((np.asarray(image).copy(), stamp))
        return image

    def close(self):
        self.closed.append(len(self.calls))


def install(tmp_path, monkeypatch, spec, tracker=None, nets=None):
    frames = tmp_path / "extra" / "3mdad-ir2"
    frames.mkdir(parents=True, exist_ok=True)
    rows, durations, masks = [], [], []
    for driver in range(1, 20):
        for action in range(1, 17):
            tones, valid = spec.get((driver, action), ([0], [True]))
            rows.extend(
                store(frames, driver, action, 1 + 2 * j, tone) for j, tone in enumerate(tones)
            )
            original = 1 if len(tones) == 1 else 2 * len(tones) - 1
            durations.append({"driver": driver, "action": action, "frames": original})
            masks.append({"driver": driver, "action": action, "valid": list(valid)})
    extra = tmp_path / "extra"
    extra.mkdir(parents=True, exist_ok=True)
    (extra / "night-two.json").write_text(json.dumps(rows))
    dest = tmp_path / "out" / "night-dev"
    dest.mkdir(parents=True, exist_ok=True)
    (dest / "durations.json").write_text(json.dumps(durations))
    (dest / "dense-valid.json").write_text(json.dumps(masks))
    for model in dense.MODELS:
        folder = dest / model
        folder.mkdir(parents=True, exist_ok=True)
        for fold in range(5):
            write_fold(folder, fold)
    monkeypatch.setattr(dense, "BASE", tmp_path)
    monkeypatch.setattr(dense, "OUT", tmp_path / "out")
    monkeypatch.setattr(coverage, "BASE", tmp_path)
    monkeypatch.setattr(night, "OUT", tmp_path / "out")
    if tracker is not None:
        monkeypatch.setattr(texting_relative, "mesh", tracker)

        def valid(image):
            return float(np.asarray(image).mean()) >= 100

        monkeypatch.setattr(texting_wide_masks, "valid", valid)
    if nets is not None:

        def session(path, options, providers=None):
            assert providers == ["CPUExecutionProvider"]
            assert options.intra_op_num_threads == 1
            assert options.inter_op_num_threads == 1
            net = Net(Path(path).name)
            nets.append(net)
            return net

        monkeypatch.setattr(night.ort, "InferenceSession", session)
    return dest, masks


def test_module_imports_neither_torch_nor_requests():
    found = imports()
    assert "torch" not in found
    assert "requests" not in found


def test_default_cli_writes_sqrt_masks_only(tmp_path, monkeypatch):
    spec = {(1, 5): ([200, 200, 0], [True, True, False])}
    calls, closed = [], []

    def mesh():
        return Mesh(calls, closed)

    dest, _masks = install(tmp_path, monkeypatch, spec, tracker=mesh)
    dense.main([])
    saved = json.loads((dest / "dense-valid.json").read_text())
    by_key = {(row["driver"], row["action"]): row for row in saved}
    assert [set(row) for row in saved] == [{"driver", "action", "valid"}] * (19 * 16)
    assert by_key[1, 5]["valid"] == [True, True, False]
    assert by_key[1, 1]["valid"] == [False]
    assert len(closed) == 19 * 16
    stamps = [stamp for _image, stamp in calls[4:7]]
    assert stamps == [0.0, 1 / 15, 2 / 15]
    image = calls[4][0]
    raw = cv2.resize(
        cv2.medianBlur((paint(200) >> 8).astype(np.uint8), 3),
        (256, 192),
        interpolation=cv2.INTER_AREA,
    )
    lut = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)
    assert np.array_equal(image, lut[raw])
    assert image[:, 0].mean() > image[:, -1].mean()
    assert not (dest / "fit-v1" / "dense.json").exists()
    assert not list((tmp_path / "out").rglob("*.tiff"))
    assert not list((tmp_path / "out").rglob("*.part"))


def test_model_samples_every_third_valid_tick(tmp_path, monkeypatch):
    tones = [200] * 13
    spec = {
        (1, 4): (tones, [True] * 13),
        (1, 6): (tones, [False] * 13),
        (2, 5): (tones, [True] * 13),
    }
    nets = []
    dest, masks = install(tmp_path, monkeypatch, spec, nets=nets)
    dense.main(["--model", "fit-v1"])
    saved = json.loads((dest / "fit-v1" / "dense.json").read_text())
    by_key = {(row["driver"], row["action"]): row for row in saved}
    assert night.HIGH == 0.25 and night.LOW == 0.15 and night.DWELL == 0.39
    assert [set(row) for row in saved] == [{"driver", "action", "valid", "scores", "starts"}] * (
        19 * 16
    )
    assert by_key[1, 4]["starts"] == [6]
    assert by_key[1, 4]["scores"][0] is not None
    assert by_key[1, 4]["scores"][1] is None and by_key[1, 4]["scores"][2] is None
    assert by_key[1, 4]["scores"][3] is not None
    assert by_key[1, 6]["scores"] == [None] * 13 and by_key[1, 6]["starts"] == []
    assert by_key[2, 5]["starts"] == [6]
    for row, cover in zip(saved, masks, strict=True):
        assert row["valid"] == cover["valid"]
        for index, score in enumerate(row["scores"]):
            sampled = row["valid"][index] and index % 3 == 0
            assert (score is None) is (not sampled)
    names = {net.name for net in nets}
    assert names == {f"fold-{fold}.onnx" for fold in range(5)}
    assert all(len(net.calls) > 0 for net in nets)
    assert not list((tmp_path / "out").rglob("*.npz"))


def test_invalid_interleaved_tick_resets_and_unsampled_do_not_start(tmp_path, monkeypatch):
    tones = [200] * 13
    valid = [True] * 13
    valid[4] = False
    spec = {(1, 5): (tones, valid), (1, 4): (tones, [True] * 13)}
    dest, _masks = install(tmp_path, monkeypatch, spec, nets=[])
    dense.main(["--model", "aux-v1"])
    saved = json.loads((dest / "aux-v1" / "dense.json").read_text())
    by_key = {(row["driver"], row["action"]): row for row in saved}
    assert by_key[1, 5]["scores"][4] is None
    assert by_key[1, 5]["starts"] == [12]
    assert 6 not in by_key[1, 5]["starts"]
    assert by_key[1, 4]["starts"] == [6]
    assert all(start % 3 == 0 for start in by_key[1, 4]["starts"])
    assert by_key[1, 4]["scores"][1] is None


def test_save_keeps_finished_clips_when_later_clip_fails(tmp_path, monkeypatch):
    dest, _masks = install(tmp_path, monkeypatch, {}, nets=[])
    calls = {"n": 0}

    def predict(_net, _frame):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("boom")
        return 0.0

    monkeypatch.setattr(night, "predict", predict)
    with pytest.raises(RuntimeError, match="boom"):
        dense.run_model("fit-v1")
    saved = json.loads((dest / "fit-v1" / "dense.json").read_text())
    assert saved == [
        {
            "driver": 1,
            "action": 1,
            "valid": [True],
            "scores": [0.0],
            "starts": [],
        }
    ]
    assert not list(dest.rglob("*.part"))


def test_rejects_duration_mismatch_and_bad_crc(tmp_path, monkeypatch):
    dest, _masks = install(tmp_path, monkeypatch, {}, tracker=lambda: pytest.fail("mesh"))
    path = dest / "durations.json"
    rows = json.loads(path.read_text())
    rows[0]["frames"] = 3
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="frames"):
        dense.run_masks()

    dest, _masks = install(tmp_path, monkeypatch, {}, tracker=lambda: pytest.fail("mesh"))
    manifest = tmp_path / "extra" / "night-two.json"
    rows = json.loads(manifest.read_text())
    rows[0]["crc"] = (rows[0]["crc"] + 1) & 0xFFFFFFFF
    manifest.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="crc"):
        dense.run_masks()
    assert json.loads((dest / "dense-valid.json").read_text())[0]["valid"] == [True]


def test_close_runs_when_process_fails(tmp_path, monkeypatch):
    closed = []

    class Boom:
        def process(self, _image, _stamp):
            raise RuntimeError("boom")

        def close(self):
            closed.append(True)

    dest, before = install(tmp_path, monkeypatch, {}, tracker=Boom)
    with pytest.raises(RuntimeError, match="boom"):
        dense.run_masks()
    assert closed == [True]
    assert json.loads((dest / "dense-valid.json").read_text()) == before
