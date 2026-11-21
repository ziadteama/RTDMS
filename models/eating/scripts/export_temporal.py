"""Export a temporal head checkpoint to fixed-window ONNX."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.models.temporal_export import export_temporal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    print(export_temporal(args.checkpoint, args.out)["parity"])


if __name__ == "__main__":
    main()
