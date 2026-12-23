"""Synthetic paired night score comparison. No real clips and no inference."""

import ast
import json
import sys
from math import ceil
from pathlib import Path

import pytest

root = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(root / "scripts"), str(root / "src"), str(root.parents[1] / "fusion/src")]
import texting_night_compare as compare  # noqa: E402
import texting_night_eval as night  # noqa: E402

HIT = [0.9, 0.9, 0.9]
MISS = [0.0, 0.0, 0.0]
FRAMES_HIT = 13


def test_reject_out_of_range_probability():
    assert not compare.score_ok(-0.001)
    assert not compare.score_ok(1.001)


def imports():
    tree = ast.parse(Path(compare.__file__).read_text(encoding="utf-8"))
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            found.update(alias.name.split(".")[0] for alias in node.names)
        elif isinstance(node, ast.ImportFrom) and node.module:
            found.add(node.module.split(".")[0])
    return found


def clip(driver, action, scores, starts, frames):
    return {
        "driver": driver,
        "action": action,
        "positive": action in night.POSITIVE,
        "scores": list(scores),
        "starts": list(starts),
        "ticks": len(scores),
        "frames": frames,
    }


def default_clip(driver, action):
    return clip(driver, action, [0.0], [], 1)


def grid(overrides):
    rows = []
    for driver in range(1, night.DRIVERS + 1):
        for action in range(1, night.ACTIONS + 1):
            rows.append(overrides.get((driver, action), default_clip(driver, action)))
    return rows


def dump_scores(rows):
    return [
        {key: row[key] for key in ("driver", "action", "positive", "scores", "starts", "ticks")}
        for row in rows
    ]


def dump_durations(rows):
    packed = [
        {"driver": row["driver"], "action": row["action"], "frames": row["frames"]} for row in rows
    ]
    packed.reverse()
    return packed


def write_case(tmp_path, fit_rows, aux_rows, durations=None):
    dest = tmp_path / "night-dev"
    (dest / "fit-v1").mkdir(parents=True)
    (dest / "aux-v1").mkdir(parents=True)
    (dest / "fit-v1" / "scores.json").write_text(json.dumps(dump_scores(fit_rows)))
    (dest / "aux-v1" / "scores.json").write_text(json.dumps(dump_scores(aux_rows)))
    (dest / "durations.json").write_text(json.dumps(durations or dump_durations(fit_rows)))
    return dest


def install(tmp_path, monkeypatch, fit_rows, aux_rows, durations=None):
    dest = write_case(tmp_path, fit_rows, aux_rows, durations)
    monkeypatch.setattr(compare, "OUT", tmp_path)
    return dest


def paired_case():
    fit = {
        (1, 4): clip(1, 4, HIT, [2], FRAMES_HIT),
        (1, 5): clip(1, 5, MISS, [], FRAMES_HIT),
        (2, 6): clip(2, 6, HIT, [2], FRAMES_HIT),
        (3, 5): clip(3, 5, HIT, [2], FRAMES_HIT),
        (4, 6): clip(4, 6, [None, None, None], [], FRAMES_HIT),
        (5, 7): clip(5, 7, MISS, [], FRAMES_HIT),
    }
    aux = {
        (1, 4): clip(1, 4, HIT, [2], FRAMES_HIT),
        (1, 5): clip(1, 5, HIT, [2], FRAMES_HIT),
        (2, 6): clip(2, 6, MISS, [], FRAMES_HIT),
        (3, 5): clip(3, 5, HIT, [2], FRAMES_HIT),
        (4, 6): clip(4, 6, [None, None, None], [], FRAMES_HIT),
        (5, 7): clip(5, 7, HIT, [2], FRAMES_HIT),
    }
    return grid(fit), grid(aux)


def test_module_stays_offline():
    found = imports()
    assert "torch" not in found
    assert "requests" not in found
    assert "cv2" not in found
    assert "onnxruntime" not in found
    source = Path(compare.__file__).read_text(encoding="utf-8")
    assert "HIGHS" not in source and "DWELLS" not in source
    assert night.HIGH == 0.25 and night.LOW == 0.15 and night.DWELL == 0.39


def test_run_writes_paired_metrics_gains_and_false_counts(tmp_path, monkeypatch):
    fit_rows, aux_rows = paired_case()
    dest = install(tmp_path, monkeypatch, fit_rows, aux_rows)
    report = compare.main([])
    saved = json.loads((dest / "aux-v1" / "paired.json").read_text())
    assert saved == report
    negative_frames = sum(row["frames"] for row in fit_rows if not row["positive"])
    hours = negative_frames / 30 / 3600
    assert saved["aux-v1"]["negative_frames"] == negative_frames
    assert saved["aux-v1"]["estimated_negative_hours"] == pytest.approx(hours)
    assert saved["aux-v1"]["assumed_source_fps"] == 30
    assert saved["fit-v1"]["fresh_hits"] == 2
    assert saved["aux-v1"]["fresh_hits"] == 2
    assert saved["fit-v1"]["positives"] == 38 and saved["aux-v1"]["misses"] == 36
    assert saved["fit-v1"]["false_starts"] == 1
    assert saved["aux-v1"]["false_starts"] == 2
    assert saved["fit-v1"]["false_per_hour"] == pytest.approx(1 / hours)
    assert saved["aux-v1"]["false_per_hour"] == pytest.approx(2 / hours)
    sampled = night.metrics(
        [
            {
                "positive": row["positive"],
                "starts": row["starts"],
                "ticks": row["ticks"],
            }
            for row in fit_rows
        ]
    )
    assert saved["fit-v1"]["false_per_hour"] != pytest.approx(sampled["false_per_hour"])
    assert saved["gains"] == [{"driver": 1, "action": 5}]
    assert saved["losses"] == [{"driver": 2, "action": 6}]
    assert saved["false_counts"]["fit-v1"]["4"] == 1
    assert saved["false_counts"]["aux-v1"]["4"] == 1
    assert saved["false_counts"]["aux-v1"]["7"] == 1
    assert saved["false_counts"]["fit-v1"]["7"] == 0
    assert saved["false_counts"]["fit-v1"]["5"] == 0
    assert not (dest / "fit-v1" / "paired.json").exists()
    assert not (dest / "fit-v1" / "metrics.json").exists()
    assert not (dest / "aux-v1" / "metrics.json").exists()
    assert set(dest.rglob("*.json")) == {
        dest / "durations.json",
        dest / "fit-v1" / "scores.json",
        dest / "aux-v1" / "scores.json",
        dest / "aux-v1" / "paired.json",
    }
    assert not list(dest.rglob("*.part"))


def test_ticks_follow_ceil_frames_over_six(tmp_path, monkeypatch):
    fit_rows, aux_rows = paired_case()
    dest = install(tmp_path, monkeypatch, fit_rows, aux_rows)
    compare.run()
    for row in fit_rows:
        assert row["ticks"] == ceil(row["frames"] / 6)
    durations = json.loads((dest / "durations.json").read_text())
    assert durations[0]["driver"] == 19 and durations[0]["action"] == 16


def test_rejects_incomplete_duplicate_and_bad_ticks(tmp_path, monkeypatch):
    fit_rows, aux_rows = paired_case()
    dest = install(tmp_path, monkeypatch, fit_rows, aux_rows)
    durations = json.loads((dest / "durations.json").read_text())
    (dest / "durations.json").write_text(json.dumps(durations[1:]))
    with pytest.raises(ValueError, match="groups"):
        compare.run()
    assert not (dest / "aux-v1" / "paired.json").exists()

    dest = install(tmp_path / "dup", monkeypatch, fit_rows, aux_rows)
    durations = json.loads((dest / "durations.json").read_text())
    durations.append(durations[0])
    (dest / "durations.json").write_text(json.dumps(durations))
    with pytest.raises(ValueError, match="groups"):
        compare.run()

    dest = install(tmp_path / "ticks", monkeypatch, fit_rows, aux_rows)
    durations = json.loads((dest / "durations.json").read_text())
    durations[0]["frames"] = durations[0]["frames"] + 6
    (dest / "durations.json").write_text(json.dumps(durations))
    with pytest.raises(ValueError, match="ticks"):
        compare.run()


def test_rejects_positive_mask_score_and_start_drift(tmp_path, monkeypatch):
    fit_rows, aux_rows = paired_case()
    dest = install(tmp_path, monkeypatch, fit_rows, aux_rows)
    scores = json.loads((dest / "fit-v1" / "scores.json").read_text())
    scores[0]["positive"] = True
    (dest / "fit-v1" / "scores.json").write_text(json.dumps(scores))
    with pytest.raises(ValueError, match="positive"):
        compare.run()

    dest = install(tmp_path / "mask", monkeypatch, fit_rows, aux_rows)
    scores = json.loads((dest / "aux-v1" / "scores.json").read_text())
    target = next(row for row in scores if row["driver"] == 4 and row["action"] == 6)
    target["scores"] = [0.0, None, None]
    (dest / "aux-v1" / "scores.json").write_text(json.dumps(scores))
    with pytest.raises(ValueError, match="mask"):
        compare.run()

    dest = install(tmp_path / "nan", monkeypatch, fit_rows, aux_rows)
    scores = json.loads((dest / "fit-v1" / "scores.json").read_text())
    scores[0]["scores"] = [float("nan")]
    (dest / "fit-v1" / "scores.json").write_text(json.dumps(scores))
    with pytest.raises(ValueError, match="score"):
        compare.run()

    dest = install(tmp_path / "start", monkeypatch, fit_rows, aux_rows)
    scores = json.loads((dest / "aux-v1" / "scores.json").read_text())
    target = next(row for row in scores if row["driver"] == 1 and row["action"] == 5)
    target["starts"] = []
    (dest / "aux-v1" / "scores.json").write_text(json.dumps(scores))
    with pytest.raises(ValueError, match="starts"):
        compare.run()
    assert not (dest / "aux-v1" / "paired.json").exists()
