"""Synthetic checks for val-only relative phone ablation."""

import inspect
import json
import sys
from pathlib import Path

import numpy as np
import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root.parents[1] / "fusion/src")]
from texting_phone_eval import combine  # noqa: E402
from texting_relative_eval import (  # noqa: E402
    DWELLS,
    EAR_DX,
    EAR_DY,
    EAR_FACTOR,
    HIGHS,
    MODEL,
    NAMES,
    PHONE_CUT,
    SCALE,
    SPLIT,
    SUPPORT_FLOOR,
    load_relative,
    matched,
    relative,
    run,
    scores_for,
    search,
    support,
)
from texting_wide_eval import evaluate  # noqa: E402

SHA = "abc123"


def clock(n, dt=0.2):
    return np.round(dt * np.arange(n), 10)


def clip(events, scores, valid=None, driver="d1", file="synthetic.mp4"):
    scores = np.asarray(scores, float)
    mask = np.ones(len(scores), bool) if valid is None else np.asarray(valid, bool)
    video = dict(events=events, driver=driver, file=file)
    return video, clock(len(scores)), scores, mask


def write_export(folder, sha=SHA):
    path = folder / "phone-head"
    path.mkdir(parents=True, exist_ok=True)
    (path / "export.json").write_text(json.dumps(dict(sha256=sha)), encoding="utf-8")


def write_relative(
    folder,
    i,
    video,
    t,
    p,
    q,
    dy,
    dx,
    valid,
    source=None,
    times=None,
    sha=SHA,
    drop=None,
):
    payload = dict(
        source=video["file"] if source is None else source,
        t=t if times is None else times,
        p=np.asarray(p, float),
        q=np.asarray(q, float),
        dy=np.asarray(dy, float),
        dx=np.asarray(dx, float),
        valid=np.asarray(valid, bool),
        sha=sha,
    )
    if drop:
        payload.pop(drop)
    dest = folder / "relative-v1"
    dest.mkdir(parents=True, exist_ok=True)
    np.savez(dest / f"val-{i}.npz", **payload)


def shard(q, dy, dx, valid=None):
    q = np.asarray(q, float)
    n = len(q)
    mask = np.ones(n, bool) if valid is None else np.asarray(valid, bool)
    return dict(q=q, dy=np.asarray(dy, float), dx=np.asarray(dx, float), valid=mask)


def test_grid_and_label_free_signals():
    assert SPLIT == "val" and MODEL == "large"
    assert HIGHS == (0.25, 0.45) and DWELLS == (0.39, 0.79)
    assert SCALE == 0.15 and PHONE_CUT == 0.15
    assert EAR_DY == 0.1 and EAR_DX == 1.25 and EAR_FACTOR == 0.1
    assert SUPPORT_FLOOR == 0.25
    assert NAMES == ("action", "gated", "relative", "support")
    for fn in (relative, support, combine):
        assert "events" not in inspect.signature(fn).parameters
        assert "label" not in inspect.signature(fn).parameters
        assert "valid" not in inspect.signature(fn).parameters
    src = Path(__file__).resolve().parents[1] / "scripts" / "texting_relative_eval.py"
    text = src.read_text(encoding="utf-8")
    assert "load(SPLIT, MODEL" in text
    assert "texting_wide_eval" in text and "evaluate" in text
    assert '"test"' not in text and "'test'" not in text
    assert "torch" not in text


def test_relative_downweights_near_ear_only():
    p = np.array([0.8, 0.8, 0.8, 0.8, 0.8])
    q = np.array([0.3, 0.3, 0.3, 0.1, 0.3])
    dy = np.array([0.05, 0.1, 0.05, 0.05, 0.05])
    dx = np.array([1.0, 1.0, 1.25, 1.0, 1.0])
    gated = combine(p, q, 0.15)
    got = relative(p, q, dy, dx)
    assert got[0] == pytest.approx(gated[0] * 0.1)
    assert got[1] == pytest.approx(gated[1])
    assert got[2] == pytest.approx(gated[2])
    assert got[3] == pytest.approx(gated[3])
    assert got[4] == pytest.approx(gated[4] * 0.1)


def test_support_uses_low_phone_or_floor():
    p = np.array([0.8, 0.8, 0.8, 0.4])
    q = np.array([0.3, 0.3, 0.1, 0.15])
    dy = np.array([0.2, 0.05, 0.4, 0.1])
    got = support(p, q, dy)
    assert got[0] == pytest.approx(0.8)
    assert got[1] == pytest.approx(0.8 * 0.25)
    assert got[2] == pytest.approx(0.8 * 0.25)
    assert got[3] == pytest.approx(0.4)
    with pytest.raises(ValueError, match="shape"):
        support([0.5, 0.5], [0.5], [0.2])
    with pytest.raises(ValueError, match="shape"):
        relative([0.5], [0.5], [0.2, 0.2], [0.1])


def test_matched_intersection_for_all_controls():
    valid = np.array([True, True, False, True])
    data = [clip([[0.0, 0.8, 5]], [0.9, 0.9, 0.9, 0.1], valid)]
    shards = [shard([0.8] * 4, [0.2] * 4, [0.2] * 4, [True, False, False, True])]
    base = matched(data, shards)
    assert np.array_equal(base[0][3], [True, False, False, True])
    for name in NAMES:
        scored = scores_for(name, base, shards)
        assert np.array_equal(scored[0][3], base[0][3])
    changed = [clip([[0.0, 0.8, 0]], [0.9, 0.9, 0.9, 0.1], valid)]
    assert np.array_equal(
        scores_for("relative", matched(changed, shards), shards)[0][2],
        scores_for("relative", base, shards)[0][2],
    )


def test_search_matches_evaluate_and_keeps_fields():
    data = [
        clip([[0.0, 2.0, 5]], [0.9] * 10),
        clip([[0.0, 2.0, 0]], [0.9] * 10, driver="d2"),
    ]
    shards = [
        shard([1.0] * 10, [0.3] * 10, [0.2] * 10),
        shard([0.0] * 10, [0.3] * 10, [0.2] * 10),
    ]
    rows = search(data, shards)
    assert len(rows) == len(NAMES) * len(HIGHS) * len(DWELLS)
    action = next(
        r for r in rows if r["name"] == "action" and r["high"] == 0.25 and r["dwell"] == 0.39
    )
    exact = evaluate("val", matched(data, shards), 0.25, 0.39)
    assert action["stats"] == exact["stats"]
    assert action["strict_stats"] == exact["strict_stats"]
    assert action["false_labels"] == exact["false_labels"]
    gated = next(
        r for r in rows if r["name"] == "gated" and r["high"] == 0.25 and r["dwell"] == 0.39
    )
    scored = scores_for("gated", matched(data, shards), shards)
    expect = evaluate("val", scored, 0.25, 0.39)
    assert gated["stats"] == expect["stats"]
    assert gated["strict_stats"] == expect["strict_stats"]
    assert gated["false_labels"] == expect["false_labels"]
    assert all(r["split"] == "val" for r in rows)
    assert all("name" in r and "high" in r and "dwell" in r for r in rows)
    assert all("stats" in r and "strict_stats" in r and "false_labels" in r for r in rows)


def test_load_relative_match_and_mismatch_count(tmp_path):
    video, t, p, valid = clip([[0.0, 1.0, 5]], [0.5] * 5, [True, True, False, True, True])
    data = [(video, t, p, valid)]
    write_export(tmp_path)
    q = np.linspace(0.0, 0.4, 5)
    dy = np.full(5, 0.2)
    dx = np.full(5, 0.3)
    shard_valid = np.array([True, False, False, True, True])
    write_relative(tmp_path, 0, video, t, p, q, dy, dx, shard_valid)
    shards, mismatch = load_relative(data, tmp_path)
    assert mismatch == 1
    assert np.array_equal(shards[0]["q"], q)
    write_relative(tmp_path, 0, video, t, p, q, dy, dx, shard_valid, sha="other")
    with pytest.raises(ValueError, match="sha"):
        load_relative(data, tmp_path)
    write_relative(tmp_path, 0, video, t, p, q, dy, dx, shard_valid, source="other.mp4")
    with pytest.raises(ValueError, match="source"):
        load_relative(data, tmp_path)
    write_relative(tmp_path, 0, video, t, p, q, dy, dx, shard_valid, times=t + 0.01)
    with pytest.raises(ValueError, match="clock"):
        load_relative(data, tmp_path)
    bad_p = p.copy()
    bad_p[2] = 0.9
    write_relative(tmp_path, 0, video, t, bad_p, q, dy, dx, shard_valid)
    with pytest.raises(ValueError, match="action"):
        load_relative(data, tmp_path)
    write_relative(tmp_path, 0, video, t, p, q[:4], dy, dx, shard_valid)
    with pytest.raises(ValueError, match="shape"):
        load_relative(data, tmp_path)
    write_relative(tmp_path, 0, video, t, p, q, dy, dx, shard_valid, drop="dy")
    with pytest.raises(ValueError, match="keys"):
        load_relative(data, tmp_path)
    nan_q = q.copy()
    nan_q[1] = np.nan
    write_relative(tmp_path, 0, video, t, p, nan_q, dy, dx, shard_valid)
    with pytest.raises(ValueError, match="finite"):
        load_relative(data, tmp_path)


def test_run_val_only_writes_metrics(tmp_path, monkeypatch, capsys):
    import texting_relative_eval as rel

    video, t, p, valid = clip([[0.0, 2.0, 5], [2.0, 4.0, 0]], [0.9] * 10 + [0.1] * 10)
    data = [(video, t, p, valid)]
    write_export(tmp_path)
    write_relative(
        tmp_path,
        0,
        video,
        t,
        p,
        np.array([0.8] * 10 + [0.0] * 10),
        np.array([0.3] * 20),
        np.array([0.2] * 20),
        valid,
    )
    seen = []

    def fake_load(split, name, root=None):
        seen.append((split, name, Path(root)))
        if split != "val":
            raise AssertionError("test split")
        return data

    monkeypatch.setattr(rel, "load", fake_load)
    report = run(tmp_path)
    saved = json.loads((tmp_path / "relative-v1" / "metrics.json").read_text(encoding="utf-8"))
    printed = capsys.readouterr().out.strip()
    assert printed == "0"
    assert seen == [("val", "large", tmp_path)]
    assert isinstance(saved, list) and len(saved) == 16
    assert saved[0]["name"] == "action" and saved[0]["high"] == 0.25 and saved[0]["dwell"] == 0.39
    assert saved == json.loads(json.dumps(report["rows"]))
    assert report["mismatch"] == 0
    assert all("stats" in row and "strict_stats" in row and "false_labels" in row for row in saved)
