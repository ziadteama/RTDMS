import json
import runpy
import sys
from pathlib import Path

import pytest

from rtdms_eating.inference.temporal_filter import FilterParams
from rtdms_eating.training.events import (
    Interval,
    Segment,
    Stream,
    load_probs,
    load_segments,
    replay,
    score,
    select_best,
    sweep,
)

EATING = (0.05, 0.9, 0.05)
NORMAL = (0.9, 0.05, 0.05)


def test_load_and_replay(tmp_path: Path) -> None:
    path = tmp_path / "probs.csv"
    path.write_text(
        "driver,video,source,split,t_s,label,p_NORMAL,p_EATING,p_DRINKING\n"
        "d,v,syndd,val,0.91,UNLABELLED,0.05,0.9,0.05\n"
        "d,w,dad,test,0.0,NORMAL,0.9,0.05,0.05\n"
        "d,v,syndd,val,0.0,UNLABELLED,0.9,0.05,0.05\n"
        "d,v,syndd,val,0.35,EATING,0.1,0.8,0.1\n",
        encoding="utf-8",
    )
    anno = tmp_path / "segments.csv"
    anno.write_text(
        "driver,split,video,segment_id,start_s,end_s,label,source_label\n"
        "d,val,v,0,0.4,0.95,EATING,Class 4\n"
        "d,test,w,1,0.0,2.0,NORMAL,idle\n",
        encoding="utf-8",
    )
    streams = load_probs(path, "val")
    assert list(streams) == [("d", "v")]
    params = FilterParams(ema_tau_s=0, min_on_s=0, reset_gap_s=2, stale_s=0.6)
    intervals, uncertain = replay(streams["d", "v"], params)
    assert intervals == [Interval("EATING", 0.35, 0.91, 0.9)]
    assert uncertain == 0.35
    assert load_segments(anno, "val") == [Segment("d", "v", 0.4, 0.95, "EATING", "Class 4")]


def test_event_metrics_and_breakdowns() -> None:
    key = ("d", "v")
    dad = ("tester", "clip")
    streams = {
        key: Stream("syndd", [(0, NORMAL), (0.28, NORMAL), (100, NORMAL)]),
        dad: Stream("dad", [(0, NORMAL), (20, NORMAL)]),
    }
    segments = [
        Segment(*key, 10, 15, "EATING", "Class 4"),
        Segment(*key, 25, 30, "EATING", "Class 4"),
        Segment(*key, 40, 45, "EATING", "Class 4"),
        Segment(*key, 50, 55, "DRINKING", "Class 1"),
        Segment(*key, 70, 76, "NORMAL", "Class 13"),
    ]
    pred = {
        key: (
            [
                Interval("EATING", 9, 11, 0.9),
                Interval("EATING", 23.5, 24, 0.9),  # Precision-only pre-grace.
                Interval("EATING", 31, 32, 0.9),  # Recall via post-grace.
                Interval("DRINKING", 41, 43, 0.9),
                Interval("EATING", 71, 75, 0.9),
                Interval("EATING", 91, 93, 0.9),
            ],
            6.0,
        ),
        dad: ([], 0.0),
    }
    result = score(pred, segments, streams, grace_s=2)
    eating = result["classes"]["EATING"]
    assert (eating["n_events"], eating["caught"], eating["wrong_class"]) == (3, 2, 1)
    assert eating["recall"] == pytest.approx(2 / 3)
    assert eating["delay_median_s"] == 2.5  # Delays are -1 and +6 seconds.
    assert eating["delay_p90_s"] == pytest.approx(5.3)
    assert eating["predicted_intervals"] == 5
    assert eating["true_positive_intervals"] == 3
    assert eating["false_alarms"] == 2
    assert eating["non_target_seconds"] == 105
    assert eating["fa_per_hour"] == pytest.approx(7200 / 105)
    assert eating["precision"] == 0.6
    assert eating["fa_breakdown"] == {"Class 13": 1, "UNLABELLED": 1}
    assert result["classes"]["DRINKING"]["caught"] == 0
    assert result["classes"]["DRINKING"]["fa_breakdown"] == {"Class 4": 1}
    assert result["per_source"]["dad"]["classes"]["EATING"]["recall"] is None
    assert result["per_driver"]["d"]["classes"]["EATING"]["non_target_seconds"] == 85
    assert result["uncertain_fraction"] == 0.05


def test_fa_denominator_clips_and_unions_target_time() -> None:
    key = ("d", "v")
    streams = {key: Stream("syndd", [(10, NORMAL), (11.5, NORMAL), (25, NORMAL)])}
    segments = [
        Segment(*key, 8, 13, "EATING", "Class 4"),
        Segment(*key, 12, 15, "EATING", "Class 4"),
        Segment(*key, 26, 28, "EATING", "Class 4"),
    ]
    result = score({key: ([], 0)}, segments, streams)
    assert result["classes"]["EATING"]["non_target_seconds"] == 10


def test_sweep_and_budget_selection() -> None:
    key = ("d", "v")
    streams = {key: Stream("syndd", [(0, NORMAL), (0.23, EATING), (0.47, EATING)])}
    segments = [Segment(*key, 0.3, 0.42, "EATING", "Class 4")]
    base = FilterParams(ema_tau_s=0, min_on_s=0, warmup_s=0)
    rows = sweep(streams, segments, {"enter_EATING": [0.6, 0.95]}, base=base)
    assert [row["EATING_recall"] for row in rows] == [1, 0]
    assert select_best(rows, "EATING") == rows[0]
    for recall, fa in ((1, 5.1), (0.75, 4), (0.75, 3)):
        rows.append({"EATING_recall": recall, "EATING_fa_per_hour": fa})
    assert select_best(rows[2:], "EATING") == rows[-1]
    assert select_best(rows[2:], "EATING", budget=2) is None


def test_disabled_events_keep_ground_truth_and_denominators() -> None:
    key = ("d", "v")
    streams = {key: Stream("syndd", [(0, NORMAL), (1, EATING), (2, EATING), (3, NORMAL)])}
    segments = [Segment(*key, 1, 2, "EATING", "Class 4")]
    params = FilterParams(enabled_activities=("DRINKING",), warmup_s=0, min_on_s=0, ema_tau_s=0)
    pred = {key: replay(streams[key], params)}
    assert all(interval.label != "EATING" for interval in pred[key][0])
    report = score(pred, segments, streams, enabled_activities=params.enabled_activities)
    eating = report["classes"]["EATING"]
    assert eating["status"] == "disabled"
    assert eating["n_events"] == 1
    assert eating["caught"] is eating["recall"] is eating["fa_per_hour"] is None
    assert eating["predicted_intervals"] == 0
    assert eating["non_target_seconds"] == 2
    assert report["classes"]["DRINKING"]["non_target_seconds"] == 3
    rows = sweep(streams, segments, {"min_on_s": [0]}, base=params)
    assert select_best(rows, "EATING") is None


def test_skip_only_intervals_are_ignored_and_keep_exposure() -> None:
    key = ("eatsense_20210518", "meal")
    streams = {key: Stream("eatsense", [(0, NORMAL), (20, NORMAL)])}
    segments = [
        Segment(*key, 1, 2, "EATING", "eat it", "run"),
        Segment(*key, 2, 4, "SKIP", "chewing", "run"),
        Segment(*key, 4, 5, "EATING", "eat it", "run"),
        Segment(*key, 1, 5, "EATING", "eat it", "event"),
        Segment(*key, 10, 13, "SKIP", "chewing", "run"),
        Segment(*key, 13, 15, "NORMAL", "other", "run"),
    ]
    ignored = Interval("EATING", 2, 4, 0.9)
    only_ignored = score({key: ([ignored], 0)}, segments, streams, grace_s=0)
    metrics = only_ignored["classes"]["EATING"]
    assert (metrics["n_events"], metrics["caught"], metrics["predicted_intervals"]) == (1, 0, 0)
    assert metrics["non_target_seconds"] == 18

    intervals = [
        ignored,
        Interval("EATING", 4, 5, 0.9),
        Interval("EATING", 10, 12, 0.9),
        Interval("EATING", 12, 14, 0.9),
    ]
    metrics = score({key: (intervals, 0)}, segments, streams, grace_s=0)["classes"]["EATING"]
    assert metrics["caught"] == metrics["true_positive_intervals"] == metrics["false_alarms"] == 1
    assert metrics["precision"] == 0.5
    assert metrics["fa_per_hour"] == 200
    assert metrics["fa_breakdown"] == {"other": 1}


def test_score_events_cli_filters_sources(tmp_path: Path, monkeypatch) -> None:
    probs = tmp_path / "probs.csv"
    probs.write_text(
        "driver,video,source,split,t_s,p_NORMAL,p_EATING,p_DRINKING\n"
        "e,meal,eatsense,val,0,0.9,0.05,0.05\n"
        "e,meal,eatsense,val,10,0.9,0.05,0.05\n"
        "s,clip,syndd,val,0,0.9,0.05,0.05\n"
        "s,clip,syndd,val,50,0.9,0.05,0.05\n",
        encoding="utf-8",
    )
    segments = tmp_path / "segments.csv"
    segments.write_text(
        "driver,split,video,segment_id,start_s,end_s,label,source_label,kind\n"
        "e,val,meal,1,2,3,EATING,eat it,run\n"
        "e,val,meal,2,2,3,EATING,eat it,event\n"
        "e,val,meal,3,3,4,SKIP,chewing,run\n"
        "s,val,clip,4,2,3,EATING,Class 4,\n",
        encoding="utf-8",
    )
    out = tmp_path / "report"
    script = Path(__file__).resolve().parents[1] / "scripts" / "score_events.py"
    monkeypatch.setattr(
        sys,
        "argv",
        [
            str(script),
            "--probs",
            str(probs),
            "--segments",
            str(segments),
            "--split",
            "val",
            "--source",
            "eatsense",
            "--out",
            str(out),
        ],
    )
    runpy.run_path(str(script), run_name="__main__")
    report = json.loads((out / "events.json").read_text(encoding="utf-8"))
    assert report["source"] == "eatsense"
    assert list(report["per_source"]) == ["eatsense"]
    assert list(report["per_driver"]) == ["e"]
    assert report["stream_seconds"] == 10
    assert report["classes"]["EATING"]["n_events"] == 1
