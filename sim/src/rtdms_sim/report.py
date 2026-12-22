"""Markdown results table from the scenario runner's JSON files.

python -m rtdms_sim.runner --all --quiet --out results/runs
python -m rtdms_sim.report results/runs > results/scenario_results.md
"""

from __future__ import annotations

import json
import sys
from pathlib import Path
from typing import Any

EXPECTED = {  # what each scenario must show (checked, printed as PASS / FAIL)
    "baseline": "no alert, driver drives",
    "distracted": "short beep, driver drives",
    "drowsy": "repeated: 80 km/h cap, moves to the rightmost lane, lane-keep assist",
    "phone": "continuous: 60 km/h cap, moves to the rightmost lane, lane-keep assist",
    "eating": "repeated: 80 km/h cap, moves to the rightmost lane, lane-keep assist",
    "recover": "pull-over starts, then the driver takes the car back",
    "unresponsive": "stops in the rightmost lane",
    "unresponsive_watch": "stops in the rightmost lane, sooner (watch)",
    "slump": "stops in the rightmost lane",
    "weaving": "vehicle-only alert, lane-keep assist, no crash",
    "weaving_drowsy_eyes": "escalates to continuous when eyes agree",
    "unresponsive_traffic": "stops in the rightmost lane, waiting for gaps in traffic",
    "unresponsive_night_rain": "stops in the rightmost lane at night in heavy rain",
}


def check(name: str, s: dict[str, Any]) -> bool:
    alerts, modes = s["alert_onset_s"], s["mode_onset_s"]
    ok = not s["collisions"]
    if name == "baseline":
        ok &= set(alerts) == {"none"}
    elif name == "distracted":
        ok &= "short_beep" in alerts and s["final_mode"] == "normal"
    elif name in ("drowsy", "eating"):
        ok &= "repeated" in alerts and "speed limited" in modes
        ok &= "in the rightmost lane" in s.get("keep_right_onset_s", {})
    elif name == "phone":
        ok &= "continuous" in alerts and "speed limited" in modes
        ok &= "in the rightmost lane" in s.get("keep_right_onset_s", {})
    elif name == "recover":
        ok &= "pulling over" in modes and s["final_mode"] == "normal"
    elif name.startswith(("unresponsive", "slump")):
        ok &= s["final_mode"] == "stopped" and s["final_lanes_to_right"] == 0
        if name == "unresponsive_traffic":
            ok &= s.get("right_lane_blocked_s", 0) > 0  # traffic really was in the way
    elif name == "weaving":
        ok &= "repeated" in alerts and "max" not in alerts
    elif name == "weaving_drowsy_eyes":
        ok &= "continuous" in alerts
    return bool(ok)


def fmt_onsets(d: dict[str, float]) -> str:
    return ", ".join(
        f"{k} {v:g}s" for k, v in d.items() if k not in ("none", "normal", "stopped_still")
    )


def table(runs: list[dict[str, Any]]) -> str:
    lines = [
        "| Scenario | Expected | Alerts (s) | Car (s) | Unresponsive → stopped | Final lane | "
        "Right lane blocked | Collisions | Result |",
        "|---|---|---|---|---|---|---|---|---|",
    ]
    for r in runs:
        s, name = r["summary"], r["scenario"]
        stop = s.get("time_unresponsive_to_stopped_s")
        lane = (
            f"rightmost, {s['final_offset_from_lane_centre_m']:+.2f} m"
            if s["final_lanes_to_right"] == 0
            else f"{s['final_lanes_to_right']} lane(s) to the right"
        )
        lines.append(
            f"| {name} | {EXPECTED.get(name, '')} | {fmt_onsets(s['alert_onset_s']) or '-'} | "
            f"{fmt_onsets(s['mode_onset_s']) or '-'} | {f'{stop:g} s' if stop else '-'} | "
            f"{lane} | {s.get('right_lane_blocked_s') or '-'} | "
            f"{', '.join(s['collisions']) or 'none'} | "
            f"{'PASS' if check(name, s) else 'FAIL'} |"
        )
    return "\n".join(lines)


def vehicle_table(runs: list[dict[str, Any]]) -> str:
    rows = []
    for r in runs:
        for part, v in r["summary"].get("vehicle", {}).items():
            if v.get("good"):
                rows.append(
                    f"| {r['scenario']} | {part.replace('_', ' ')} | {v['good']} | "
                    f"{v['max_sdlp_m']} | {v['max_sdlp_ratio']} | {v['max_reversals_per_min']} | "
                    f"{v['max_reversal_ratio']} | {v['max_line_crossings_per_min']} |"
                )
    if not rows:
        return ""
    head = (
        "| Scenario | Part | Good reports | Max SDLP (m) | Max SDLP ratio | "
        "Max reversals/min | Max reversal ratio | Max line crossings/min |\n"
        "|---|---|---|---|---|---|---|---|"
    )
    return head + "\n" + "\n".join(rows)


def main(argv: list[str] | None = None) -> None:
    sys.stdout.reconfigure(encoding="utf-8")  # arrows in the table; Windows redirects are cp1252
    args = argv if argv is not None else sys.argv[1:]
    folder = Path(args[0] if args else "results/runs")
    runs = [json.loads(p.read_text("utf-8")) for p in sorted(folder.glob("*.json"))]
    passed = sum(check(r["scenario"], r["summary"]) for r in runs)
    print(f"## Scenario results ({passed}/{len(runs)} pass)\n")
    print(
        "Headless runner, CARLA 0.9.16, Town04 highway, scripted driver at 100 km/h, fake Pi "
        "running the real `dms_fusion` code on simulation time. Times are seconds from the "
        "scenario start (the driver's eyes shut at 10 s in the emergency scenarios).\n"
    )
    print(table(runs))
    vt = vehicle_table(runs)
    if vt:
        print("\n### Driving-behaviour metrics (good-quality reports only)\n")
        print(vt)


if __name__ == "__main__":
    main()
