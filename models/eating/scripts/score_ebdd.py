"""Replay EBDD stream probabilities and score whole-video eating detection."""

import argparse
import csv
import json
import sys
from dataclasses import replace
from math import isfinite
from pathlib import Path

import yaml
from score_events import _cell, _grid

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.config import load_inference_config
from rtdms_eating.training.events import (
    load_probs,
    load_segments,
    score_ebdd,
    select_best,
    sweep_ebdd,
)


def _markdown(report: dict) -> str:
    lines = [
        f"# EBDD eating scores ({report['split']})",
        "",
        f"EATING is {report['status']}.",
        "Mean EATING fraction is averaged across eating videos. FA/h uses non-eating video time.",
    ]
    for heading, groups in (
        ("Overall", {"All": report}),
        ("Per driver", report["per_driver"]),
        ("Per video label", report["per_label"]),
    ):
        lines += [
            "",
            f"## {heading}",
            "",
            (
                "| Group | Videos | Eating videos caught / total | Mean EATING fraction "
                "| False alarms | Non-eating seconds | FA/h |"
            ),
            "| --- | ---: | ---: | ---: | ---: | ---: | ---: |",
        ]
        for group, metrics in groups.items():
            values = [
                group,
                metrics["videos"],
                f"{_cell(metrics['caught'])} / {metrics['eating_videos']}",
                metrics["mean_eating_fraction"],
                metrics["false_alarms"],
                metrics["non_eating_seconds"],
                metrics["fa_per_hour"],
            ]
            lines.append("| " + " | ".join(map(_cell, values)) + " |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probs", type=Path, required=True)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--split", choices=("val", "test"), required=True)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "inference.yaml")
    parser.add_argument("--force-enable", choices=("EATING",), help="Enable EATING for diagnosis")
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--sweep", help="YAML file or inline mapping for enter_EATING and min_on_s")
    parser.add_argument("--fa-budget", type=float, default=5.0, help="Selection limit in FA/h")
    args = parser.parse_args()
    if args.sweep is not None and args.split != "val":
        parser.error("EBDD sweeps are allowed only on the val split")
    if not isfinite(args.fa_budget) or args.fa_budget < 0:
        parser.error("--fa-budget must be finite and nonnegative")

    try:
        params = load_inference_config(args.config).temporal
        if args.force_enable and args.force_enable not in params.enabled_activities:
            params = replace(
                params, enabled_activities=(*params.enabled_activities, args.force_enable)
            )
        streams = load_probs(args.probs, args.split, source="ebdd")
        segments = load_segments(args.segments, args.split, source="ebdd")
        report = score_ebdd(streams, segments, params)
        report.update(
            split=args.split,
            enabled_activities=params.enabled_activities,
            force_enable=args.force_enable,
            enter_EATING=params.enter["EATING"],
            min_on_s=params.min_on_s,
        )
        rows = (
            sweep_ebdd(streams, segments, _grid(args.sweep), base=params, split=args.split)
            if args.sweep is not None
            else []
        )
        args.out.mkdir(parents=True, exist_ok=True)
        (args.out / "ebdd_events.json").write_text(
            json.dumps(report, indent=2) + "\n", encoding="utf-8"
        )
        (args.out / "ebdd_events.md").write_text(_markdown(report), encoding="utf-8")
        if rows:
            with (args.out / "sweep.csv").open("w", encoding="utf-8", newline="") as file:
                writer = csv.DictWriter(file, fieldnames=list(rows[0]))
                writer.writeheader()
                writer.writerows(rows)
            selection = {
                "fa_budget": args.fa_budget,
                "best": select_best(rows, "EATING", args.fa_budget),
            }
            (args.out / "best_params.json").write_text(
                json.dumps(selection, indent=2) + "\n", encoding="utf-8"
            )
    except (OSError, TypeError, ValueError, KeyError, yaml.YAMLError) as exc:
        parser.error(str(exc))

    print(f"EBDD reports written to {args.out}")


if __name__ == "__main__":
    main()
