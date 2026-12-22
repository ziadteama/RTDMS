"""Session log: one CSV row per tick, preceded by one `# {json}` line with the run's settings.

No images and no biometrics beyond what the car needs (alert pattern, eyes open yes/no): the
project rule is no persistent biometric storage. Logs go to sim/sessions/ (git-ignored).
"""

from __future__ import annotations

import csv
import json
import time
from pathlib import Path
from typing import Any, TextIO

FIELDS = [
    "t",
    "mode",
    "alert",
    "emergency",
    "episode",
    "dms_online",
    "eyes_open",
    "speed_kmh",
    "speed_cap_kmh",
    "driver_steer",
    "driver_throttle",
    "driver_brake",
    "applied_steer",
    "applied_throttle",
    "applied_brake",
    "assisting",
    "road_id",
    "lane_id",
    "lanes_to_right",
    "lane_offset_m",
    "heading_err_deg",
    "pullover_phase",
    "move_phase",
    "hazards",
    "took_over",
    "v_quality",
    "v_sdlp_m",
    "v_sdlp_ratio",
    "v_reversals_per_min",
    "v_reversal_ratio",
    "v_line_crossings_per_min",
    "v_min_tlc_s",
    "v_speed_sd_kmh",
]


class SessionLog:
    def __init__(self, directory: Path, meta: dict[str, Any]) -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / time.strftime("session_%Y%m%d_%H%M%S.csv")
        self._f: TextIO = self.path.open("w", newline="", encoding="utf-8")
        self._f.write("# " + json.dumps(meta) + "\n")
        self._w = csv.DictWriter(self._f, fieldnames=FIELDS, extrasaction="ignore")
        self._w.writeheader()

    def row(self, values: dict[str, Any]) -> None:
        self._w.writerow({k: _fmt(v) for k, v in values.items()})

    def close(self) -> None:
        self._f.close()


def _fmt(v: Any) -> Any:
    if isinstance(v, float):
        return round(v, 4)
    if v is None:
        return ""
    return v


def read_session(path: Path) -> tuple[dict[str, Any], list[dict[str, str]]]:
    with path.open(encoding="utf-8") as f:
        first = f.readline()
        meta = json.loads(first[2:]) if first.startswith("# ") else {}
        rows = list(csv.DictReader(f))
    return meta, rows
