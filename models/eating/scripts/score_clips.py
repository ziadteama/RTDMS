"""Score whole-clip predictions from an evaluate.py probability export."""

import argparse
import json
import sys
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating import CLASSES
from rtdms_eating.training.clips import (
    ACTIVITIES,
    DEFAULT_ENTER,
    load_clips,
    score_clips,
    sweep_clips,
)


def _threshold(value: object) -> float:
    if isinstance(value, bool) or not isinstance(value, (int, float, str)):
        raise TypeError(f"Invalid threshold {value!r}")
    threshold = float(value)
    if not 0 <= threshold <= 1:
        raise ValueError(f"Threshold must be in [0, 1]: {value!r}")
    return threshold


def _pct(value: float | None) -> str:
    return "—" if value is None else f"{value:.2f}%"


def _markdown(report: dict) -> str:
    lines = [
        f"# Clip scores for {report['source']} ({report['split']})",
        "",
        "Thresholds: "
        + ", ".join(f"{label}={value:g}" for label, value in report["enter"].items()),
        f"Clips without probabilities: {len(report['missing_clips'])}",
        "",
        "| Class | Caught / total | Recall | NORMAL false flags |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label in CLASSES:
        recall = report["recall"][label]
        flags = report["normal_false_flags"].get(label)
        false_flags = f"{flags['count']} ({_pct(flags['pct'])})" if flags else "—"
        lines.append(
            f"| {label} | {recall['caught']} / {recall['total']} | "
            f"{_pct(recall['pct'])} | {false_flags} |"
        )
    lines += [
        "",
        "## Confusion matrix",
        "",
        "| Actual / predicted | " + " | ".join(CLASSES) + " |",
        "| --- | ---: | ---: | ---: |",
    ]
    for label, counts in report["confusion"].items():
        lines.append(f"| {label} | " + " | ".join(str(counts[key]) for key in CLASSES) + " |")
    lines += [
        "",
        "## NORMAL false flags by activity",
        "",
        "| Activity | NORMAL clips | Flagged EATING | Flagged DRINKING |",
        "| --- | ---: | ---: | ---: |",
    ]
    for activity, counts in report["normal_false_flags_by_source_label"].items():
        name = activity.replace("|", "\\|")
        lines.append(f"| {name} | {counts['total']} | {counts['EATING']} | {counts['DRINKING']} |")
    return "\n".join(lines) + "\n"


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--probs", type=Path, required=True)
    parser.add_argument("--segments", type=Path, required=True)
    parser.add_argument("--split", choices=("train", "val", "test"), required=True)
    parser.add_argument("--source", required=True)
    parser.add_argument(
        "--out", type=Path, help="Report directory (defaults to the probs directory)"
    )
    parser.add_argument("--enter", nargs="+", default=[], metavar="CLASS=THRESHOLD")
    parser.add_argument("--sweep", help="Inline YAML mapping of activity classes to thresholds")
    parser.add_argument(
        "--fa-budget-pct", type=float, help="Maximum NORMAL false flag %% per class"
    )
    args = parser.parse_args()

    try:
        enter = DEFAULT_ENTER.copy()
        for item in args.enter:
            label, sep, value = item.partition("=")
            if not sep or label not in ACTIVITIES:
                raise ValueError(f"Expected EATING=value or DRINKING=value, got {item!r}")
            enter[label] = _threshold(value)
        clips, missing = load_clips(args.probs, args.segments, args.split, args.source)
        report = score_clips(clips, enter)
        report.update(split=args.split, source=args.source, missing_clips=missing)
        best = None
        if args.sweep is not None:
            budget = args.fa_budget_pct
            if budget is None or not 0 <= budget <= 100:
                raise ValueError("--sweep requires --fa-budget-pct in [0, 100]")
            grid = yaml.safe_load(args.sweep)
            if (
                not isinstance(grid, dict)
                or not grid
                or grid.keys() - set(ACTIVITIES)
                or any(not isinstance(values, list) or not values for values in grid.values())
            ):
                raise ValueError("--sweep must map EATING or DRINKING to nonempty threshold lists")
            thresholds = {label: [_threshold(value) for value in grid[label]] for label in grid}
            best = sweep_clips(clips, thresholds, budget, enter)
        out = args.out or args.probs.parent
        out.mkdir(parents=True, exist_ok=True)
        (out / "clip_scores.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        (out / "clip_scores.md").write_text(_markdown(report), encoding="utf-8")
        if best is not None:
            (out / "best_params.json").write_text(
                json.dumps(best, indent=2) + "\n", encoding="utf-8"
            )
    except (OSError, TypeError, ValueError, yaml.YAMLError) as exc:
        parser.error(str(exc))
    print(f"Clip scores written to {out}")


if __name__ == "__main__":
    main()
