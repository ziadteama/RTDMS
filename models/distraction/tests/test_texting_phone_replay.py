"""Synthetic checks for laptop YOLO phone-teacher replay. No real media or weights."""

import hashlib
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_phone_replay as replay  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def save_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in arrays.items():
            buf = io.BytesIO()
            np.save(buf, np.asanyarray(value))
            archive.writestr(name + ".npy", buf.getvalue())


def write_export(folder, blob=b"synthetic-large"):
    folder.mkdir(parents=True, exist_ok=True)
    digest = hashlib.sha256(blob).hexdigest()
    (folder / "mirror.onnx").write_bytes(blob)
    (folder / "export.json").write_text(json.dumps({"sha256": digest}), encoding="utf-8")
    return digest


def video(name="synthetic.mp4"):
    return dict(file=name, bytes=12, driver="d1", split="val", events=[])


class Boxes:
    def __init__(self, conf, xyxy):
        self.conf = np.asarray(conf, np.float32)
        self.xyxy = np.asarray(xyxy, np.float32)

    def __len__(self):
        return len(self.conf)


class Result:
    def __init__(self, boxes):
        self.boxes = boxes


class FakeModel:
    def __init__(self, results=None):
        self.results = results
        self.calls = []

    def predict(self, images, **kwargs):
        self.calls.append((len(images), kwargs, images[0].shape, int(images[0][0, 0, 0])))
        if self.results is not None:
            return self.results
        out = []
        for image in images:
            if image[10, 10, 0] == 0:
                out.append(Result(Boxes([], np.zeros((0, 4), np.float32))))
            else:
                out.append(
                    Result(
                        Boxes(
                            [0.2, 0.8],
                            [[64, 48, 128, 96], [320, 240, 480, 360]],
                        )
                    )
                )
        return out


def setup_val(tmp_path, monkeypatch, n=4, source="synthetic.mp4"):
    digest = write_export(tmp_path / "large")
    t = clock(n)
    item = video(source)
    save_npz(
        tmp_path / "large" / f"val-0-{digest[:16]}.npz",
        t=t,
        p=np.zeros(n),
        source=source,
        good=np.ones(n, bool),
    )
    weights = tmp_path / "teacher.pt"
    weights.write_bytes(b"local-coco-weights")
    seen = []

    def fake_records(split, allow_test=False):
        seen.append((split, allow_test))
        if split != "val" or allow_test:
            raise AssertionError("val only")
        return [item]

    class FakeDecode:
        def __init__(self, video, chunk):
            self.video = video
            self.chunk = chunk
            self.t = None

        def __iter__(self):
            frames = np.full((n, replay.HEIGHT, replay.WIDTH), 40, np.uint8)
            frames[:, 0, 0] = 7
            yield replay.clean(frames)
            self.t = t.copy()

    monkeypatch.setattr(replay, "records", fake_records)
    monkeypatch.setattr(replay, "Decode", FakeDecode)
    monkeypatch.setattr(replay, "SOURCE", tmp_path)
    return digest, item, t, weights, seen


def test_clean_matches_scaled_timestamp_rect():
    frames = np.zeros((2, replay.HEIGHT, replay.WIDTH), np.uint8)
    replay.clean(frames)
    assert replay.Y0 == 442 and replay.X0 == 250 and replay.X1 == 600
    assert frames[0, 442, 250] == 112
    assert frames[0, 479, 599] == 112
    assert frames[0, 441, 250] == 0
    assert frames[0, 442, 249] == 0
    assert frames[0, 442, 600] == 0


def test_best_phone_and_absent_zeros():
    score, box = replay.best(Result(None))
    assert score == 0.0 and np.array_equal(box, np.zeros(4, np.float32))
    score, box = replay.best(Result(Boxes([], np.zeros((0, 4)))))
    assert score == 0.0 and np.array_equal(box, np.zeros(4, np.float32))
    score, box = replay.best(Result(Boxes([0.2, 0.9], [[0, 0, 64, 48], [320, 240, 640, 480]])))
    assert score == pytest.approx(0.9)
    assert np.allclose(box, [0.5, 0.5, 1.0, 1.0])


def test_variant_and_weights_guards(tmp_path):
    assert replay.safe_variant("phone-v1") == "phone-v1"
    for bad in ("large", "phone-", "phone-v1/../x", "../phone-v1", "phone v1"):
        with pytest.raises(ValueError, match="variant"):
            replay.safe_variant(bad)
    with pytest.raises(ValueError, match="weights"):
        replay.load_model(tmp_path / "missing.pt")
    onnx = tmp_path / "teacher.onnx"
    onnx.write_bytes(b"x")
    with pytest.raises(ValueError, match="weights"):
        replay.load_model(onnx)


def test_import_stays_lazy():
    assert "ultralytics" not in sys.modules
    source = Path(replay.__file__).read_text(encoding="utf-8")
    assert "from ultralytics import YOLO" in source
    assert "import ultralytics" not in source.split("def load_model", 1)[0]


def test_run_saves_atomic_val_cache(tmp_path, monkeypatch):
    _, item, t, weights, seen = setup_val(tmp_path, monkeypatch)
    model = FakeModel()
    monkeypatch.setattr(replay, "load_model", lambda path: model)
    replay.run(weights, root=tmp_path, workers=2, batch=16)
    assert seen == [("val", False)]
    path = tmp_path / "phone-v1" / "val-0.npz"
    assert path.exists() and not path.with_suffix(".part").exists()
    with np.load(path) as saved:
        assert saved["source"].item() == item["file"]
        assert np.array_equal(saved["t"], t)
        assert saved["phone"].dtype == np.float32 and saved["phone"].shape == (4,)
        assert saved["box"].shape == (4, 4)
        assert np.allclose(saved["phone"], 0.8)
        assert np.allclose(saved["box"][0], [0.5, 0.5, 0.75, 0.75])
        assert saved["weights"].item() == hashlib.sha256(b"local-coco-weights").hexdigest()
        settings = json.loads(saved["settings"].item())
        assert settings["class_id"] == 67 and settings["size"] == 640
        assert settings["conf"] == 0.01 and settings["max_det"] == 5
    assert model.calls[0][1]["classes"] == [67]
    assert model.calls[0][1]["conf"] == 0.01
    assert model.calls[0][1]["max_det"] == 5
    assert model.calls[0][1]["save"] is False
    assert model.calls[0][1]["verbose"] is False
    assert model.calls[0][1]["device"] == 0
    assert model.calls[0][2] == (replay.HEIGHT, replay.WIDTH, 3)
    replay.run(weights, root=tmp_path)
    assert len(model.calls) == 1


def test_class_id_zero_and_limit(tmp_path, monkeypatch):
    setup_val(tmp_path, monkeypatch)
    extra = video("other.mp4")
    digest = hashlib.sha256(b"synthetic-large").hexdigest()
    save_npz(
        tmp_path / "large" / f"val-1-{digest[:16]}.npz",
        t=clock(4),
        p=np.zeros(4),
        source=extra["file"],
        good=np.ones(4, bool),
    )

    def two(split, allow_test=False):
        assert split == "val" and not allow_test
        return [video(), extra]

    monkeypatch.setattr(replay, "records", two)
    model = FakeModel()
    monkeypatch.setattr(replay, "load_model", lambda path: model)
    weights = tmp_path / "teacher.pt"
    replay.run(weights, class_id=0, limit=1, variant="phone-spec", root=tmp_path)
    assert (tmp_path / "phone-spec" / "val-0.npz").exists()
    assert not (tmp_path / "phone-spec" / "val-1.npz").exists()
    assert model.calls[0][1]["classes"] == [0]


def test_cache_drift_and_clock(tmp_path, monkeypatch):
    _, item, t, weights, _ = setup_val(tmp_path, monkeypatch)
    model = FakeModel()
    monkeypatch.setattr(replay, "load_model", lambda path: model)
    replay.run(weights, root=tmp_path)
    path = tmp_path / "phone-v1" / "val-0.npz"
    with np.load(path) as saved:
        payload = {k: saved[k] for k in saved.files}
    payload["source"] = "drift.mp4"
    save_npz(path, **payload)
    with pytest.raises(ValueError, match="cache drift"):
        replay.run(weights, root=tmp_path)
    payload["source"] = item["file"]
    payload["t"] = t + 0.01
    save_npz(path, **payload)
    with pytest.raises(ValueError, match="cache drift"):
        replay.run(weights, root=tmp_path)

    class BadDecode:
        def __init__(self, video, chunk):
            self.t = None

        def __iter__(self):
            yield np.full((4, replay.HEIGHT, replay.WIDTH), 40, np.uint8)
            self.t = t + 0.2

    path.unlink()
    monkeypatch.setattr(replay, "Decode", BadDecode)
    with pytest.raises(ValueError, match="time"):
        replay.run(weights, root=tmp_path)


def test_expected_source_mismatch(tmp_path, monkeypatch):
    setup_val(tmp_path, monkeypatch, source="synthetic.mp4")
    digest = hashlib.sha256(b"synthetic-large").hexdigest()
    save_npz(
        tmp_path / "large" / f"val-0-{digest[:16]}.npz",
        t=clock(4),
        p=np.zeros(4),
        source="other.mp4",
        good=np.ones(4, bool),
    )
    monkeypatch.setattr(replay, "load_model", lambda path: FakeModel())
    with pytest.raises(ValueError, match="source"):
        replay.run(tmp_path / "teacher.pt", root=tmp_path)


def test_decode_chunks_showinfo_and_mask(tmp_path, monkeypatch):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"0123456789ab")
    item = dict(file="clip.mp4", bytes=12)
    frames = np.full((3, replay.HEIGHT, replay.WIDTH), 9, np.uint8)
    log = b"n:0 pts_time:0.0\nn:1 pts_time:0.2\nn:2 pts_time:0.4\n"

    class FakeProc:
        def __init__(self, cmd, stdout, stderr):
            self.cmd = cmd
            self.stdout = io.BytesIO(frames.tobytes())
            stderr.write(log)
            self._code = 0

        def wait(self):
            return self._code

    monkeypatch.setattr(replay, "SOURCE", tmp_path)
    monkeypatch.setattr(replay.subprocess, "Popen", FakeProc)
    decoded = replay.Decode(item, 2)
    chunks = list(decoded)
    assert [len(c) for c in chunks] == [2, 1]
    assert chunks[0][0, replay.Y0, replay.X0] == 112
    assert chunks[0][0, 0, 0] == 9
    assert np.allclose(decoded.t, [0.0, 0.2, 0.4])
    cmd = replay.ffmpeg_cmd(source)
    assert "fps=5," + replay.CROP + ",showinfo" in cmd[cmd.index("-vf") + 1]
    assert "scale=640:480:flags=area" in replay.CROP
    assert "format=gray" in replay.CROP
    assert cmd[cmd.index("-f") + 1] == "rawvideo"


def test_cli_defaults_and_no_test_split(monkeypatch):
    called = []

    def fake_run(*args):
        called.append(args)

    monkeypatch.setattr(replay, "run", fake_run)
    replay.main(["--weights", "local.pt"])
    assert called[0][0] == Path("local.pt")
    assert called[0][1:] == (67, 640, 16, 2, "phone-v1", None)
    replay.main(["--weights", "spec.pt", "--class-id", "0", "--limit", "3"])
    assert called[1][1] == 0 and called[1][6] == 3
    with pytest.raises(SystemExit):
        replay.main(["--weights", "local.pt", "test"])
