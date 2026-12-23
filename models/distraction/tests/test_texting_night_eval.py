"""Synthetic night texting eval: preprocess, folds, sqrt mask, fresh starts."""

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
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
import texting_night_eval as night  # noqa: E402

SPEC = {
    (1, 4): ([200] * 5, [True] * 5),
    (1, 5): ([200], [True]),
    (1, 6): ([200] * 3, [False] * 3),
    (2, 5): ([200, 200, 200, 200, 0, 0, 200, 200, 200], [True] * 9),
    (4, 6): ([0, 0, 200, 200, 200, 200, 200], [True] * 7),
}


def imports():
    tree = ast.parse(Path(night.__file__).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def paint(value):
    image = np.zeros((48, 64), np.uint16)
    image[:, :32] = np.uint16((value << 8) | 3)
    image[:, 32:] = np.uint16(((value // 5) << 8) | 1)
    return image


def store(folder, driver, action, frame, value):
    name = f"IR2_SUB{driver}ACT{action}F{frame}.tiff"
    path = folder / name
    if not cv2.imwrite(str(path), paint(value)):
        raise RuntimeError("imwrite")
    crc = zlib.crc32(path.read_bytes()) & 0xFFFFFFFF
    return {"driver": driver, "action": action, "frame": frame, "name": name, "crc": crc}


def build(folder, spec):
    rows, coverage = [], []
    for driver in range(1, 20):
        for action in range(1, 17):
            tones, sqrt = spec.get((driver, action), ([0], [True]))
            rows.extend(
                store(folder, driver, action, 1 + 6 * j, tone) for j, tone in enumerate(tones)
            )
            coverage.append(
                {"driver": driver, "action": action, "raw": [True] * len(tones), "sqrt": list(sqrt)}
            )
    return rows, coverage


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


def install(tmp_path, monkeypatch, spec, nets):
    frames = tmp_path / "extra" / "3mdad-ir2"
    frames.mkdir(parents=True, exist_ok=True)
    rows, coverage = build(frames, spec)
    (tmp_path / "extra" / "night-six.json").write_text(json.dumps(rows))
    dest = tmp_path / "out" / "night-dev"
    fit = dest / "fit-v1"
    fit.mkdir(parents=True, exist_ok=True)
    (dest / "coverage.json").write_text(json.dumps(coverage))
    for fold in range(5):
        write_fold(fit, fold)
    monkeypatch.setattr(night, "BASE", tmp_path)
    monkeypatch.setattr(night, "OUT", tmp_path / "out")

    def session(path, options, providers=None):
        assert providers == ["CPUExecutionProvider"]
        assert options.intra_op_num_threads == 1
        assert options.inter_op_num_threads == 1
        net = Net(Path(path).name)
        nets.append(net)
        return net

    monkeypatch.setattr(night.ort, "InferenceSession", session)
    return fit, coverage


def test_module_imports_neither_torch_nor_requests():
    found = imports()
    assert "torch" not in found
    assert "requests" not in found
    assert "texting_night" not in found


def test_prepare_uses_high_byte_lut_and_no_flip(tmp_path, monkeypatch):
    folder = tmp_path / "extra" / "3mdad-ir2"
    folder.mkdir(parents=True)
    row = store(folder, 1, 1, 1, 200)
    monkeypatch.setattr(night, "BASE", tmp_path)
    image = paint(200)
    grey = cv2.medianBlur((image >> 8).astype(np.uint8), 3)
    small = cv2.resize(grey, (256, 192), interpolation=cv2.INTER_AREA)
    expect = np.rint(np.sqrt(np.arange(256) * 255)).astype(np.uint8)[small]
    assert np.array_equal(night.prepare(row["name"], row["crc"]), expect)
    assert expect[:, 0].mean() > expect[:, -1].mean()
    bad = store(folder, 1, 1, 7, 200)
    encoded = cv2.imencode(".png", np.zeros((8, 8), np.uint8))[1].tobytes()
    (folder / bad["name"]).write_bytes(encoded)
    with pytest.raises(ValueError, match="image"):
        night.prepare(bad["name"], zlib.crc32(encoded) & 0xFFFFFFFF)


def test_probability_is_stable_and_input_is_normalized():
    hot = np.zeros((1, 16), np.float32)
    hot[0, 4] = hot[0, 5] = 1000
    assert night.probability(hot) == pytest.approx(1)
    flat = np.full((1, 16), 1000, np.float32)
    assert night.probability(flat) == pytest.approx(2 / 16)
    cold = np.zeros((1, 16), np.float32)
    cold[0, 3] = 1000
    assert night.probability(cold) == pytest.approx(0)
    with pytest.raises(ValueError, match="logits"):
        night.probability(np.zeros((1, 8)))
    seen = {}

    class Probe:
        def run(self, _unused, feeds):
            seen["x"] = feeds["grey"].copy()
            return [np.zeros((1, 16), np.float32)]

    frame = np.full((192, 256), 226, np.uint8)
    assert night.predict(Probe(), frame) == pytest.approx(2 / 16)
    expect = (frame.astype(np.float32) / 255 - 0.45) / 0.225
    assert seen["x"].shape == (1, 1, 192, 256)
    assert np.allclose(seen["x"], expect)


def test_metrics_keep_invalid_misses_and_first_fresh_start():
    rows = [
        {"positive": True, "scores": [None, None], "starts": [], "ticks": 2},
        {"positive": True, "scores": [0.9] * 9, "starts": [2, 8], "ticks": 9},
        {"positive": False, "scores": [0.9] * 5, "starts": [2, 4], "ticks": 5},
        {"positive": False, "scores": [0.0], "starts": [], "ticks": 1},
    ]
    got = night.metrics(rows)
    assert got["fresh_hits"] == 1 and got["positives"] == 2 and got["misses"] == 1
    assert got["false_starts"] == 2 and got["negative_clips"] == 2 and got["negative_ticks"] == 6
    assert got["median_frame_offset"] == 12 and got["p95_frame_offset"] == 12
    assert got["median_seconds"] == 0.4 and got["p95_seconds"] == 0.4
    assert got["false_per_hour"] == pytest.approx(2 / (6 * 0.2 / 3600))


def test_run_scores_fresh_starts_from_sqrt_mask(tmp_path, monkeypatch):
    nets = []
    fit, coverage = install(tmp_path, monkeypatch, SPEC, nets)
    assert json.loads((fit / "fold-0.json").read_text())["heldout_drivers"] == [1, 6, 11, 16]
    report = night.main([])
    saved = json.loads((fit / "scores.json").read_text())
    by_key = {(row["driver"], row["action"]): row for row in saved}
    assert night.HIGH == 0.25 and night.LOW == 0.15 and night.DWELL == 0.39
    assert [(row["driver"], row["action"]) for row in saved] == [
        (d, a) for d in range(1, 20) for a in range(1, 17)
    ]
    assert by_key[1, 4]["starts"] == [2] and by_key[1, 4]["positive"] is False
    assert by_key[1, 5]["starts"] == [] and by_key[1, 5]["positive"] is True
    assert by_key[1, 6]["scores"] == [None, None, None] and by_key[1, 6]["starts"] == []
    assert by_key[2, 5]["starts"] == [2, 8]
    assert by_key[4, 6]["starts"] == [4]
    assert [score is None for score in by_key[2, 5]["scores"]] == [False] * 9
    for row, cover in zip(saved, coverage, strict=True):
        assert [score is None for score in row["scores"]] == [not flag for flag in cover["sqrt"]]
    assert report["fresh_hits"] == 2 and report["positives"] == 38 and report["misses"] == 36
    assert report["false_starts"] == 1 and report["negative_clips"] == 266
    assert report["negative_ticks"] == 270
    assert report["median_frame_offset"] == 18 and report["p95_frame_offset"] == 24
    assert report["median_seconds"] == 0.6 and report["p95_seconds"] == 0.8
    assert report["false_per_hour"] == pytest.approx(1 / (270 * 0.2 / 3600))
    assert json.loads((fit / "metrics.json").read_text())["misses"] == 36
    names = {net.name for net in nets}
    assert names == {f"fold-{fold}.onnx" for fold in range(5)}
    assert all(net.calls for net in nets)
    assert not list((tmp_path / "out").rglob("*.tiff"))
    assert not list((tmp_path / "out").rglob("*.part"))
    assert not list((tmp_path / "out").rglob("*.npz"))


def test_save_keeps_finished_clips_when_later_clip_fails(tmp_path, monkeypatch):
    fit, _coverage = install(tmp_path, monkeypatch, {}, [])
    calls = {"n": 0}

    def predict(_net, _frame):
        calls["n"] += 1
        if calls["n"] > 1:
            raise RuntimeError("boom")
        return 0.0

    monkeypatch.setattr(night, "predict", predict)
    with pytest.raises(RuntimeError, match="boom"):
        night.run()
    saved = json.loads((fit / "scores.json").read_text())
    assert saved == [
        {"driver": 1, "action": 1, "positive": False, "scores": [0.0], "starts": [], "ticks": 1}
    ]
    assert not (fit / "metrics.json").exists()
    assert not list(fit.rglob("*.part"))


def manifest_path(tmp_path):
    return tmp_path / "extra" / "night-six.json"


def test_rejects_unsorted_gap_name_and_crc(tmp_path, monkeypatch):
    install(tmp_path, monkeypatch, {}, [])
    path = manifest_path(tmp_path)
    rows = json.loads(path.read_text())
    rows[0], rows[1] = rows[1], rows[0]
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="unsorted"):
        night.run()

    install(tmp_path, monkeypatch, {(1, 1): ([0, 0], [True, True])}, [])
    rows = json.loads(path.read_text())
    rows[1]["frame"] = 13
    rows[1]["name"] = "IR2_SUB1ACT1F13.tiff"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="frames"):
        night.run()

    install(tmp_path, monkeypatch, {}, [])
    rows = json.loads(path.read_text())
    rows[0]["name"] = "bad.tiff"
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="name"):
        night.run()

    fit, _coverage = install(tmp_path, monkeypatch, {}, [])
    rows = json.loads(path.read_text())
    rows[0]["crc"] = (rows[0]["crc"] + 1) & 0xFFFFFFFF
    path.write_text(json.dumps(rows))
    with pytest.raises(ValueError, match="crc"):
        night.run()
    assert not (fit / "scores.json").exists()


def test_rejects_misaligned_sqrt_mask(tmp_path, monkeypatch):
    cover_path = tmp_path / "out" / "night-dev" / "coverage.json"
    install(tmp_path, monkeypatch, {}, [])
    cover = json.loads(cover_path.read_text())
    cover[0], cover[1] = cover[1], cover[0]
    cover_path.write_text(json.dumps(cover))
    with pytest.raises(ValueError, match="alignment"):
        night.run()

    install(tmp_path, monkeypatch, {}, [])
    cover = json.loads(cover_path.read_text())
    cover[0]["sqrt"] = [1]
    cover_path.write_text(json.dumps(cover))
    with pytest.raises(ValueError, match="alignment"):
        night.run()


def test_rejects_fold_sha_and_split(tmp_path, monkeypatch):
    fit, _coverage = install(tmp_path, monkeypatch, {}, [])
    meta_path = fit / "fold-0.json"
    meta = json.loads(meta_path.read_text())
    meta["sha256"] = "0" * 64
    meta_path.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="sha256"):
        night.run()

    fit, _coverage = install(tmp_path, monkeypatch, {}, [])
    meta = json.loads(meta_path.read_text())
    meta["heldout_drivers"] = [1, 2, 3]
    meta["train_drivers"] = [4]
    meta_path.write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="split"):
        night.run()
    assert not (fit / "metrics.json").exists()
