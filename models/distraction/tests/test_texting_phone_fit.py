"""Synthetic checks for phone-head train selection and clock matching."""

import inspect
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts")]
import texting_phone_fit as fitmod  # noqa: E402
from texting_phone_fit import (  # noqa: E402
    BATCH,
    EPOCHS,
    HARD,
    LR,
    NEG_RATIO,
    PHONE_NEG,
    PHONE_POS,
    SEED,
    WORKERS,
    align,
    boxes_for_loss,
    candidate,
    load_shard,
    main,
    select,
)


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def save_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in arrays.items():
            buf = io.BytesIO()
            np.save(buf, np.asanyarray(value))
            archive.writestr(name + ".npy", buf.getvalue())


def write_shard(folder, i, video, t, label, phone, box=None, source=None, times=None):
    t = np.asarray(t, float)
    phone = np.asarray(phone, float)
    label = np.asarray(label)
    box = np.zeros((len(phone), 4)) if box is None else np.asarray(box, float)
    save_npz(
        folder / "phone-train" / f"v{i}.npz",
        source=video["file"] if source is None else source,
        t=t if times is None else times,
        label=label,
        phone=phone,
        box=box,
    )


def test_constants_and_cli_doc():
    assert EPOCHS == 6 and BATCH == 64 and LR == 0.002 and SEED == 411
    assert WORKERS == 3 and NEG_RATIO == 5
    assert PHONE_POS == 0.25 and PHONE_NEG == 0.05 and HARD == 0.15
    text = (root / "scripts" / "texting_phone_fit.py").read_text(encoding="utf-8")
    assert "records('train')" in text or 'records("train")' in text
    assert "phone-train" in text and "phone-head" in text
    assert "records('val')" not in text and 'records("val")' not in text
    assert "records('test')" not in text and 'records("test")' not in text
    assert "allow_test" not in text
    assert "export" not in text.split('"""', 2)[-1]
    doc = inspect.getdoc(fitmod)
    assert "--root" in doc and "--seed" in doc
    with pytest.raises(SystemExit) as caught:
        main(["--help"])
    assert caught.value.code == 0


def test_selection_rules_skip_ambiguous_texting():
    assert candidate(5, 0.25) == 1.0
    assert candidate(6, 0.9) == 1.0
    assert candidate(2, 0.25) == 0.5
    assert candidate(3, 0.4) == 0.5
    assert candidate(0, 0.04) == -1.0
    assert candidate(1, 0.0) == -1.0
    assert candidate(5, 0.04) == 0.0
    assert candidate(6, 0.20) == 0.0
    assert candidate(2, 0.10) == 0.0
    assert candidate(3, 0.0) == 0.0
    assert candidate(0, 0.10) == 0.0
    labels = np.array([5, 6, 2, 3, 0, 5, 0, 4])
    phones = np.array([0.8, 0.3, 0.4, 0.26, 0.01, 0.02, 0.2, 0.0])
    scores = np.zeros(len(labels))
    keep, weights, stats = select(labels, phones, scores, seed=0)
    assert keep.tolist() == [0, 1, 2, 3, 4, 7]
    assert weights.tolist() == pytest.approx([1.0, 1.0, 0.5, 0.5, 1.0, 1.0])
    assert stats["counts"]["positive"] == 4
    assert stats["counts"]["negative"] == 2
    assert stats["counts"]["skipped"] == 2
    assert stats["per_class"][5] == 1 and stats["hard_negatives"] == 0


def test_hard_negative_boost_and_cap():
    labels = np.array([5] + [0] * 12)
    phones = np.array([0.9] + [0.0] * 12)
    scores = np.array([0.0] + [0.2] * 6 + [0.0] * 6)
    keep, weights, stats = select(labels, phones, scores, seed=1)
    assert stats["counts"]["positive"] == 1
    assert stats["counts"]["negative"] == 5
    assert stats["counts"]["capped"] == 7
    assert len(keep) == 6
    kept_neg = weights[1:]
    assert set(np.round(kept_neg, 5)).issubset({1.0, 2.0})
    assert stats["hard_negatives"] == int((kept_neg == 2.0).sum())
    labels = np.array([5, 0, 0])
    phones = np.array([0.9, 0.0, 0.0])
    scores = np.array([0.0, 0.15, 0.14])
    keep, weights, stats = select(labels, phones, scores, seed=0)
    assert keep.tolist() == [0, 1, 2]
    assert weights.tolist() == pytest.approx([1.0, 2.0, 1.0])
    assert stats["hard_negatives"] == 1


def test_boxes_zero_on_negatives():
    labels = np.array([5, 0, 2])
    phones = np.array([0.8, 0.0, 0.4])
    boxes = np.array([[0.1, 0.1, 0.2, 0.2], [0.3, 0.3, 0.4, 0.4], [0.5, 0.5, 0.6, 0.6]])
    keep = np.array([0, 1, 2])
    got = boxes_for_loss(boxes, labels, phones, keep)
    assert got[0] == pytest.approx(boxes[0])
    assert got[1] == pytest.approx([0, 0, 0, 0])
    assert got[2] == pytest.approx(boxes[2])


def test_clock_align_and_shard_consistency(tmp_path):
    video = dict(file="clip.mp4")
    t = clock(4)
    labels = np.array([5, 0, 2, 6])
    phone = np.array([0.8, 0.0, 0.4, 0.3])
    box = np.linspace(0.1, 0.8, 16).reshape(4, 4)
    write_shard(tmp_path, 0, video, t, labels, phone, box)
    got_phone, got_box = load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    assert np.array_equal(got_phone, phone) and np.array_equal(got_box, box)
    shifted = t.copy()
    write_shard(tmp_path, 0, video, t, labels, phone, box, times=shifted + 0.01)
    with pytest.raises(ValueError, match="clock"):
        load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    write_shard(tmp_path, 0, video, t, labels, phone, box, source="other.mp4")
    with pytest.raises(ValueError, match="source"):
        load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    write_shard(tmp_path, 0, video, t, labels + 1, phone, box)
    with pytest.raises(ValueError, match="label"):
        load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    write_shard(tmp_path, 0, video, t, labels, phone[:3], box[:3])
    with pytest.raises(ValueError, match="shape"):
        load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    bad = phone.copy()
    bad[1] = np.nan
    write_shard(tmp_path, 0, video, t, labels, bad, box)
    with pytest.raises(ValueError, match="finite"):
        load_shard(tmp_path / "phone-train" / "v0.npz", video, t, labels)
    shard_t = np.array([0.0, 0.2, 0.4, 0.6, 0.8])
    decode_t = np.array([0.2, 0.6])
    assert align(decode_t, shard_t).tolist() == [1, 3]
    with pytest.raises(ValueError, match="clock"):
        align(np.array([0.2, 0.2]), shard_t)
    with pytest.raises(ValueError, match="clock"):
        align(np.array([0.25]), shard_t)


def test_collect_uses_train_threadpool_and_matches(tmp_path, monkeypatch):
    videos = [dict(file="a.mp4"), dict(file="b.mp4")]
    seen = []

    def fake_records(split, allow_test=False):
        seen.append(split)
        if split != "train" or allow_test:
            raise AssertionError("split")
        return videos

    def fake_decode(video):
        n = 3
        grey = np.full((n, 192, 256), 7 if video["file"] == "a.mp4" else 9, np.uint8)
        labels = np.array([5, 0, 2])
        return grey, labels, clock(n)

    monkeypatch.setattr(fitmod, "records", fake_records)
    monkeypatch.setattr(fitmod, "decode", fake_decode)
    for i, video in enumerate(videos):
        write_shard(
            tmp_path,
            i,
            video,
            clock(3),
            np.array([5, 0, 2]),
            np.array([0.8, 0.0, 0.4]),
            np.ones((3, 4)) * 0.2,
        )
    images, labels, phones, boxes = fitmod.collect(tmp_path)
    assert seen == ["train"]
    assert images.shape == (6, 192, 256)
    assert labels.tolist() == [5, 0, 2, 5, 0, 2]
    assert phones.tolist() == pytest.approx([0.8, 0.0, 0.4, 0.8, 0.0, 0.4])
    assert boxes.shape == (6, 4)
    write_shard(
        tmp_path,
        1,
        videos[1],
        clock(3),
        np.array([5, 0, 2]),
        np.array([0.8, 0.0, 0.4]),
        times=clock(3) + 0.05,
    )
    with pytest.raises(ValueError, match="clock"):
        fitmod.collect(tmp_path)


def test_train_resume_saves_head_only(tmp_path, monkeypatch):
    torch = pytest.importorskip("torch")
    videos = [dict(file="a.mp4")]
    grey = np.zeros((4, 192, 256), np.uint8)
    labels = np.array([5, 0, 2, 0])
    times = clock(4)
    phone = np.array([0.9, 0.0, 0.4, 0.0])
    box = np.array([[0.1, 0.1, 0.3, 0.3]] * 4)
    write_shard(tmp_path, 0, videos[0], times, labels, phone, box)
    (tmp_path / "large").mkdir()
    (tmp_path / "large" / "best.pt").write_bytes(b"unused")

    class Head(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.lin = torch.nn.Conv2d(2, 1, 1)

        def forward(self, fine, coarse):
            return self.lin(fine)

    class Net(torch.nn.Module):
        def __init__(self):
            super().__init__()
            self.head = Head()
            self.stem = torch.nn.Conv2d(1, 2, 1)

        def extract(self, x):
            n = len(x)
            logits = torch.zeros(n, 8, device=x.device)
            logits[:, 0] = 4
            fine = torch.ones(n, 2, 4, 4, device=x.device)
            coarse = torch.ones(n, 2, 2, 2, device=x.device)
            return logits, fine, coarse

    net = Net()

    def fake_build(path):
        assert Path(path) == tmp_path / "large" / "best.pt"
        return net

    def fake_prepare(x, augment=False):
        assert not augment
        return x.float()[:, None] / 255.0

    def fake_loss(logits, boxes, weights):
        assert logits.ndim == 4
        assert boxes.shape[-1] == 4
        return logits.square().mean() * weights.mean()

    monkeypatch.setattr(fitmod, "records", lambda split, allow_test=False: videos)
    monkeypatch.setattr(fitmod, "decode", lambda video: (grey, labels, times))
    import texting_phone_head as headmod
    import texting_wide_fit as widemod

    monkeypatch.setattr(headmod, "build", fake_build)
    monkeypatch.setattr(headmod, "loss", fake_loss)
    monkeypatch.setattr(widemod, "prepare", fake_prepare)
    if not torch.cuda.is_available():
        pytest.skip("cuda")
    stats = fitmod.fit(tmp_path, seed=3)
    folder = tmp_path / "phone-head"
    saved = json.loads((folder / "stats.json").read_text(encoding="utf-8"))
    assert saved["counts"]["positive"] == 2
    assert saved["hard_negatives"] == 0
    assert saved["per_class"]["5"] == 1 or saved["per_class"][5] == 1
    head = torch.load(folder / "epoch-6.pt", weights_only=True, map_location="cpu")
    assert set(head) == set(net.head.state_dict())
    assert "stem.weight" not in head
    first = {k: v.clone() for k, v in head.items()}
    stats2 = fitmod.fit(tmp_path, seed=3)
    assert stats2["start"] == 6
    again = torch.load(folder / "epoch-6.pt", weights_only=True, map_location="cpu")
    assert all(torch.equal(first[k], again[k]) for k in first)
    assert stats["seed"] == 3
