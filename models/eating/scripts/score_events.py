"""Replay stream probabilities and report event-level activity metrics."""

import argparse
import csv
import json
import sys
from math import isfinite
from pathlib import Path
from typing import Any

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.config import load_inference_config
from rtdms_eating.inference.temporal_filter import ACTIVITIES
from rtdms_eating.training.events import (
    load_probs,
    load_segments,
    replay,
    score,
    select_best,
    sweep,
)

COLUMNS = {
    "status": "Status",
    "n_events": "Events",
    "caught": "Caught",
    "recall": "Recall",
    "wrong_class": "Wrong class",
    "delay_median_s": "Median delay (s)",
    "delay_p90_s": "P90 delay (s)",
    "predicted_intervals": "Predicted",
    "true_positive_intervals": "True positives",
    "false_alarms": "False alarms",
    "fa_per_hour": "FA/h",
    "precision": "Precision",
}


def _cell(value: object) -> str:
    if value is None:
        return "—"
    if isinstance(value, float):
        return f"{value:.3f}"
    return str(value).replace("|", r"\|")


def _markdown(report: dict[str, Any]) -> str:
    scope = report["split"]
    if report.get("source"):
        scope += f", {report['source']}"
    lines = [
        f"# Event scores ({scope})",
        "",
        f"Grace window {report['grace_s']:g} s. Stream time {report['stream_seconds']:.3f} s.",
    ]
    for title, groups in (
        ("Overall", {"All": report}),
        ("Per driver", report["per_driver"]),
        ("Per source", report["per_source"]),
    ):
        columns = ["Group", "Class", *COLUMNS.values(), "UNCERTAIN fraction"]
        lines += [
            "",
            f"## {title}",
            "",
            "| " + " | ".join(columns) + " |",
            "| " + " | ".join(["---"] * len(columns)) + " |",
        ]
        for name, group in groups.items():
            for label, metrics in group["classes"].items():
                values = [
                    name,
                    label,
                    *(metrics[key] for key in COLUMNS),
                    group["uncertain_fraction"],
                ]
                lines.append("| " + " | ".join(map(_cell, values)) + " |")
    lines += [
        "",
        "## False alarms by source label",
        "",
        "| Class | Source label | False alarms |",
        "| --- | --- | ---: |",
    ]
    for label, metrics in report["classes"].items():
        for source_label, count in metrics["fa_breakdown"].items():
            lines.append(f"| {label} | {_cell(source_label)} | {count} |")
    return "\n".join(lines) + "\n"


def _grid(value: str) -> dict:
    if value.lstrip().startswith("{"):
        grid = yaml.safe_load(value)
    else:
        grid = yaml.safe_load(Path(value).read_text(encoding="utf-8"))
    if not isinstance(grid, dict):
        raise TypeError("sweep grid must be a mapping of parameter names to numeric lists")
    return grid


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probs", type=Path, required=True)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--split", choices=("train", "val", "test"), required=True)
    parser.add_argument("--source", help="Score and sweep only streams from this source")
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "inference.yaml")
    parser.add_argument("--grace-s", type=float, default=2.0)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sweep", help="YAML grid file or inline YAML mapping")
    parser.add_argument("--fa-budget", type=float, default=5.0, help="FA/h limit per class")
    args = parser.parse_args()
    if not isfinite(args.fa_budget) or args.fa_budget < 0:
        parser.error("--fa-budget must be finite and nonnegative")

    try:
        params = load_inference_config(args.config).temporal
        streams = load_probs(args.probs, args.split, source=args.source)
        if not streams:
            source = f" and source {args.source!r}" if args.source is not None else ""
            raise ValueError(f"no probability rows for split {args.split!r}{source}")
        segments = load_segments(args.segments, args.split)
        predicted = {key: replay(stream, params) for key, stream in streams.items()}
        report = score(
            predicted, segments, streams, args.grace_s, enabled_activities=params.enabled_activities
        )
        report.update(split=args.split, grace_s=args.grace_s, source=args.source)
        rows = (
            sweep(streams, segments, _grid(args.sweep), base=params, grace_s=args.grace_s)
            if args.sweep is not None
            else []
        )
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "events.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (args.out / "events.md").write_text(_markdown(report), encoding="utf-8")
        if rows:
            with (args.out / "sweep.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            best = {}
            for label in ACTIVITIES:
                row = select_best(rows, label, args.fa_budget)
                best[label] = (
                    None
                    if row is None
                    else {
                        "ema_tau_s": row["ema_tau_s"],
                        "enter": {name: row[f"enter_{name}"] for name in ACTIVITIES},
                        "exit": dict(params.exit),
                        "min_on_s": row["min_on_s"],
                        "min_off_s": params.min_off_s,
                        "switch_min_s": params.switch_min_s,
                        "stale_s": params.stale_s,
                        "reset_gap_s": params.reset_gap_s,
                        "warmup_s": params.warmup_s,
                        "uncertain_max_p": params.uncertain_max_p,
                        "enabled_activities": params.enabled_activities,
                    }
                )
            selection = {"fa_budget": args.fa_budget, "best_by_class": best}
            (args.out / "best_params.json").write_text(
                json.dumps(selection, indent=2) + "\n", encoding="utf-8"
            )
    except (OSError, TypeError, ValueError, KeyError, yaml.YAMLError) as exc:
        parser.error(str(exc))

    for label, metrics in report["classes"].items():
        if metrics["status"] == "disabled":
            print(f"{label}: disabled ({metrics['n_events']} ground-truth events)")
            continue
        print(
            f"{label}: {metrics['caught']}/{metrics['n_events']} caught, "
            f"precision {_cell(metrics['precision'])}, FA/h {_cell(metrics['fa_per_hour'])}"
        )
    print(f"Reports written to {args.out}")


if __name__ == "__main__":
    main()
