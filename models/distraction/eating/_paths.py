"""sys.path for the eating tools: package src, scripts/ (held_live, eating_live), action_v1/src
(held_runtime, augment). Import this first."""

import sys
from pathlib import Path

DIST = Path(__file__).resolve().parents[1]
for p in (DIST / "action_v1" / "src", DIST / "scripts", DIST / "src"):
    if str(p) not in sys.path:
        sys.path.insert(0, str(p))

HERE = Path(__file__).resolve().parent
SPLIT = HERE / "split.json"
HELD = DIST / "models" / "held_v1"
EATING = DIST / "models" / "eating_v1"
