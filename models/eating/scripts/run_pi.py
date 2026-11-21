"""Run the eating recognizer using picamera2, video replay or synthetic frames."""

import os
import sys
from pathlib import Path

if __name__ == "__main__":
    os.environ["OPENBLAS_NUM_THREADS"] = "1"
    os.environ["OMP_NUM_THREADS"] = "1"
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

    from rtdms_eating.inference.cli import main

    main("picamera2", auto_headless=True)
