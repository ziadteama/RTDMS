"""Synthetic checks for val-only phone-gated texting eval."""

import inspect
import io
import json
import sys
import zipfile
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_phone_eval import (  # noqa: E402
    BASE_DWELL,
    BASE_HIGH,
    DWELLS,
    HIGHS,
    MODEL,
    PHONE_CUT,
    SCALES,
    SPLIT,
    apply,
    audit,
    combine,
    load_phones,
    run,
    search,
)
from texting_wide_eval import evaluate  # noqa: E402


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def clip(events, scores, valid=None, driver="d1", file="synthetic.mp4"):
    scores = np.asarray(scores, float)
    mask = np.ones(len(scores), bool) if valid is None else np.asarray(valid, bool)
    video = dict(events=events, driver=driver, file=file)
    return video, clock(len(scores)), scores, mask


def save_npz(path, **arrays):
    path.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(path, "w") as archive:
        for name, value in arrays.items():
            buf = io.BytesIO()
            np.save(buf, np.asanyarray(value))
            archive.writestr(name + ".npy", buf.getvalue())


def write_phone(folder, i, video, t, phone, box=None, source=None, times=None):
    phone = np.asarray(phone, float)
    box = np.zeros((len(phone), 4)) if box is None else np.asarray(box, float)
    save_npz(
        folder / "phone-v1" / f"val-{i}.npz",
        source=video["file"] if source is None else source,
        t=t if times is None else times,
        phone=phone,
        box=box,
    )


def test_grid_and_label_free_combine():
    assert SPLIT == "val" and MODEL == "large"
    assert SCALES == (0.05, 0.15, 0.3, 0.5, 0.7)
    assert HIGHS == (0.1, 0.15, 0.25, 0.35, 0.45)
    assert DWELLS == (0.39, 0.79, 1.19)
    assert BASE_HIGH == 0.25 and BASE_DWELL == 0.39 and PHONE_CUT == 0.15
    assert "events" not in inspect.signature(combine).parameters
    assert "valid" not in inspect.signature(combine).parameters
    p = np.array([0.8, 0.4, 0.2])
    phone = np.array([0.15, 0.075, 0.0])
    got = combine(p, phone, 0.15)
    assert got == pytest.approx([0.8, 0.2, 0.0])
    src = Path(__file__).resolve().parents[1] / "scripts" / "texting_phone_eval.py"
    text = src.read_text(encoding="utf-8")
    assert "torch" not in text and "pytorch" not in text.lower()
    assert "load(SPLIT, MODEL" in text
    assert '"test"' not in text and "'test'" not in text


def test_apply_preserves_invalid_and_ignores_labels():
    valid = np.array([True, False, True, True])
    data = [clip([[0.0, 0.8, 5]], [0.9, 0.9, 0.9, 0.1], valid)]
    phones = [(np.array([1.0, 1.0, 0.0, 1.0]), np.zeros((4, 4)))]
    gated = apply(data, phones, 0.15)
    assert np.array_equal(gated[0][3], valid)
    assert gated[0][2] == pytest.approx([0.9, 0.9, 0.0, 0.1])
    changed = [clip([[0.0, 0.8, 0]], [0.9, 0.9, 0.9, 0.1], valid)]
    assert np.array_equal(apply(changed, phones, 0.15)[0][2], gated[0][2])


def test_search_matches_evaluate_and_keeps_hours():
    data = [
        clip([[0.0, 2.0, 5]], [0.9] * 10),
        clip([[0.0, 2.0, 0]], [0.9] * 10, driver="d2"),
    ]
    phones = [
        (np.ones(10), np.zeros((10, 4))),
        (np.zeros(10), np.zeros((10, 4))),
    ]
    rows = search(data, phones)
    assert len(rows) == 1 + len(SCALES) * len(HIGHS) * len(DWELLS)
    base = rows[0]
    exact = evaluate("val", data, 0.25, 0.39)
    assert base["scale"] == 0
    assert base["stats"] == exact["stats"]
    assert base["strict_stats"] == exact["strict_stats"]
    assert base["by_driver"] == exact["by_driver"]
    assert base["false_labels"] == exact["false_labels"]
    assert base["negative_hours"] == exact["stats"]["negative_hours"]
    sample = next(
        r for r in rows if r["scale"] == 0.15 and r["threshold"] == 0.25 and r["dwell"] == 0.39
    )
    gated = evaluate("val", apply(data, phones, 0.15), 0.25, 0.39)
    assert sample["stats"] == gated["stats"]
    assert sample["strict_stats"] == gated["strict_stats"]
    assert gated["stats"]["hits"] == 1
    assert gated["false_labels"] == []
    assert all(r["split"] == "val" for r in rows)


def test_audit_fractions_by_class_using_targets():
    data = [
        clip([[0.0, 1.0, 5], [1.0, 2.0, 0]], [0.2] * 10),
        clip([[0.0, 2.0, 6]], [0.2] * 10, driver="d2"),
    ]
    phones = [
        (np.array([0.2] * 5 + [0.1] * 5), np.zeros((10, 4))),
        (np.array([0.14] * 10), np.zeros((10, 4))),
    ]
    got = audit(data, phones)
    assert got[5] == dict(clips=1, with_phone=1, fraction=1.0)
    assert got[0] == dict(clips=1, with_phone=0, fraction=0.0)
    assert got[6] == dict(clips=1, with_phone=0, fraction=0.0)
    overlap = [clip([[0.0, 1.2, 5], [0.4, 1.6, 0]], [0.2] * 8)]
    # ticks 2-5 conflict; class 5 owns 0-1, class 0 owns 6-7
    hot = [(np.array([0.0, 0.0, 0.9, 0.9, 0.9, 0.9, 0.2, 0.0]), np.zeros((8, 4)))]
    mixed = audit(overlap, hot)
    assert mixed[5]["with_phone"] == 0
    assert mixed[0]["with_phone"] == 1


def test_load_phones_source_clock_shape_finite(tmp_path):
    video, t, p, valid = clip([[0.0, 1.0, 5]], [0.5] * 5)
    data = [(video, t, p, valid)]
    phone = np.linspace(0.0, 0.4, 5)
    write_phone(tmp_path, 0, video, t, phone)
    loaded = load_phones(data, tmp_path)
    assert np.array_equal(loaded[0][0], phone)
    write_phone(tmp_path, 0, video, t, phone, source="other.mp4")
    with pytest.raises(ValueError, match="source"):
        load_phones(data, tmp_path)
    write_phone(tmp_path, 0, video, t, phone, times=t + 0.01)
    with pytest.raises(ValueError, match="clock"):
        load_phones(data, tmp_path)
    write_phone(tmp_path, 0, video, t, phone[:4])
    with pytest.raises(ValueError, match="shape"):
        load_phones(data, tmp_path)
    write_phone(tmp_path, 0, video, t, phone, box=np.zeros((5, 3)))
    with pytest.raises(ValueError, match="shape"):
        load_phones(data, tmp_path)
    bad = phone.copy()
    bad[2] = np.nan
    write_phone(tmp_path, 0, video, t, bad)
    with pytest.raises(ValueError, match="finite"):
        load_phones(data, tmp_path)


def test_run_val_only_writes_comparison(tmp_path, monkeypatch):
    import texting_phone_eval as phone_eval

    video, t, p, valid = clip([[0.0, 2.0, 5], [2.0, 4.0, 0]], [0.9] * 10 + [0.1] * 10)
    data = [(video, t, p, valid)]
    write_phone(tmp_path, 0, video, t, np.array([0.8] * 10 + [0.0] * 10))
    seen = []

    def fake_load(split, name, root=None):
        seen.append((split, name, Path(root)))
        if split != "val":
            raise AssertionError("test split")
        return data

    monkeypatch.setattr(phone_eval, "load", fake_load)
    report = run(tmp_path)
    saved = json.loads((tmp_path / "phone-v1" / "comparison.json").read_text(encoding="utf-8"))
    assert seen == [("val", "large", tmp_path)]
    assert isinstance(saved, list) and saved[0]["scale"] == 0
    assert saved == json.loads(json.dumps(report["rows"]))
    assert report["audit"][5]["fraction"] == 1.0
    assert report["audit"][0]["fraction"] == 0.0
    with pytest.raises(ValueError, match="scale"):
        combine([0.5], [0.5], 0)
    with pytest.raises(ValueError, match="shape"):
        combine([0.5, 0.5], [0.5], 0.15)
