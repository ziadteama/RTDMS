"""Synthetic checks for train-only phone keyframe shards."""

import inspect
import sys
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root / "src")]
import texting_phone_trainset as trainset  # noqa: E402
from texting_phone_replay import HEIGHT, WIDTH, X0, Y0  # noqa: E402


def video(events, file="clip.mp4", size=4):
    return dict(file=file, bytes=size, events=events, driver="d1", split="train")


def frames_blob(n, fill=40):
    return np.full((n, HEIGHT, WIDTH), fill, np.uint8).tobytes()


def stderr_pts(times):
    return b"".join(f"pts_time:{t}\n".encode() for t in times)


def patch_decode(monkeypatch, tmp_path, times, payload=None, size=4):
    source = tmp_path / "clip.mp4"
    source.write_bytes(b"x" * size)
    monkeypatch.setattr(trainset, "SOURCE", tmp_path)
    blob = frames_blob(len(times)) if payload is None else payload

    def fake_run(cmd, capture_output=True, check=True):
        assert "-skip_frame" in cmd and "nokey" in cmd
        assert "scale=640:480" in " ".join(cmd)
        return SimpleNamespace(stdout=blob, stderr=stderr_pts(times))

    monkeypatch.setattr(trainset.subprocess, "run", fake_run)
    return source


class FakeBoxes:
    def __init__(self, conf, xyxy):
        self.conf = np.asarray(conf, float)
        self.xyxy = np.asarray(xyxy, np.float32)

    def __len__(self):
        return len(self.conf)


class FakeModel:
    def __init__(self):
        self.calls = []

    def predict(self, images, **kwargs):
        self.calls.append((len(images), kwargs, images[0].shape if images else None))
        out = []
        for i, _ in enumerate(images):
            if i % 2:
                out.append(SimpleNamespace(boxes=FakeBoxes([], np.zeros((0, 4)))))
            else:
                out.append(
                    SimpleNamespace(
                        boxes=FakeBoxes([0.2, 0.8], [[64, 48, 128, 96], [0, 0, 320, 240]])
                    )
                )
        return out


def test_decode_keyframes_filters_mask_and_keeps_call_eat(monkeypatch, tmp_path):
    times = [0.0, 0.5, 1.0, 1.5, 2.0, 2.5, 3.0, 3.5, 4.0, 4.5]
    patch_decode(monkeypatch, tmp_path, times)
    events = [[0.0, 2.0, 2], [2.0, 4.0, 4], [4.0, 40.0, 5]]
    t, labels, frames = trainset.decode(video(events))
    assert frames.shape[1:] == (HEIGHT, WIDTH)
    assert frames.dtype == np.uint8
    assert set(labels.tolist()) <= {2, 4, 5}
    assert 2 in labels and 4 in labels
    assert 5 not in labels
    assert np.all(t >= 0.5)
    sampled = np.array(times[::2])
    assert set(np.round(t, 5)).issubset(set(np.round(sampled, 5)))
    assert frames[0, Y0, X0] == 112
    assert frames[0, 0, 0] == 40
    overlap = [[0.0, 3.0, 2], [1.5, 6.0, 4]]
    t2, labels2, _ = trainset.decode(video(overlap))
    assert labels2.dtype.kind in "iu"
    assert 2 in labels2 and 4 in labels2
    kept = np.array(times[::2])
    conflict = (kept >= 1.5) & (kept < 3.0)
    assert not np.any(np.isin(np.round(t2, 5), np.round(kept[conflict], 5)))


def test_decode_rejects_bad_clock_and_size(monkeypatch, tmp_path):
    patch_decode(monkeypatch, tmp_path, [0.0, 0.0], size=4)
    with pytest.raises(ValueError, match="timestamps"):
        trainset.decode(video([[0.0, 2.0, 0]]))
    patch_decode(monkeypatch, tmp_path, [0.0, 1.0], size=4)
    with pytest.raises(ValueError, match="size"):
        trainset.decode(video([[0.0, 2.0, 0]], size=9))


def test_predict_best_box_absent_zeros_and_kwargs():
    model = FakeModel()
    frames = np.full((2, HEIGHT, WIDTH), 40, np.uint8)
    phone, box = trainset.predict_batch(model, frames)
    assert phone[0] == pytest.approx(0.8)
    assert box[0] == pytest.approx([0.0, 0.0, 0.5, 0.5])
    assert phone[1] == 0 and np.array_equal(box[1], np.zeros(4))
    kwargs = model.calls[0][1]
    assert kwargs["conf"] == 0.01
    assert kwargs["classes"] == [67]
    assert kwargs["device"] == 0
    assert kwargs["half"] is True
    assert kwargs["save"] is False
    assert kwargs["verbose"] is False
    assert model.calls[0][2] == (HEIGHT, WIDTH, 3)


def test_run_train_only_atomic_resume_hash(tmp_path, monkeypatch):
    weights = tmp_path / "phone.pt"
    weights.write_bytes(b"local-weights")
    videos = [
        video([[0.0, 4.0, 2]], file="a.mp4"),
        video([[0.0, 4.0, 4]], file="b.mp4"),
        video([[0.0, 4.0, 5]], file="c.mp4"),
    ]
    seen = []

    def fake_records(split, allow_test=False):
        seen.append((split, allow_test))
        if split != "train" or allow_test:
            raise AssertionError("split")
        return videos

    decoded = []

    def fake_decode(v):
        decoded.append(v["file"])
        t = np.array([1.0, 2.0, 3.0])
        labels = np.array([v["events"][0][2]] * 3)
        frames = np.full((3, HEIGHT, WIDTH), 40, np.uint8)
        return t, labels, frames

    model = FakeModel()
    monkeypatch.setattr(trainset, "records", fake_records)
    monkeypatch.setattr(trainset, "decode", fake_decode)
    monkeypatch.setattr(trainset, "load_model", lambda path: model)
    trainset.run(weights, batch=2, limit=2, root=tmp_path)
    assert seen == [("train", False)]
    assert decoded == ["a.mp4", "b.mp4"]
    shard = tmp_path / "phone-train" / "v0.npz"
    with np.load(shard) as saved:
        assert set(saved.files) == {"t", "label", "phone", "box", "source", "hash"}
        assert saved["source"].item() == "a.mp4"
        assert saved["hash"].item() == trainset.sha256(weights)
        assert saved["label"].tolist() == [2, 2, 2]
        assert saved["t"].dtype.kind == "f"
        assert saved["box"].shape == (3, 4)
        assert saved["phone"][1] == 0
    assert not (tmp_path / "phone-train" / "v2.npz").exists()
    assert list((tmp_path / "phone-train").glob("*.jpg")) == []
    decoded.clear()
    trainset.run(weights, batch=2, limit=2, root=tmp_path)
    assert decoded == []
    weights.write_bytes(b"other-weights")
    trainset.run(weights, batch=2, limit=1, root=tmp_path)
    assert decoded == ["a.mp4"]
    src = Path(trainset.__file__).read_text(encoding="utf-8")
    assert 'records("train")' in src
    assert "val" not in src and "test" not in src
    assert "records(" in inspect.getsource(trainset.run)


def test_cli_defaults(monkeypatch, tmp_path):
    called = []

    def fake_run(weights, batch, limit):
        called.append((Path(weights), batch, limit))

    monkeypatch.setattr(trainset, "run", fake_run)
    trainset.main(["--weights", str(tmp_path / "w.pt")])
    trainset.main(["--weights", str(tmp_path / "w.pt"), "--limit", "3", "--batch", "8"])
    assert called == [(tmp_path / "w.pt", 16, None), (tmp_path / "w.pt", 8, 3)]
