"""Dump frame, temporal or mean-fused probabilities for event replay."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.training.temporal_probs import dump_temporal_probs


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--features", type=Path, required=True)
    parser.add_argument("--checkpoint", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--fuse", choices=("temporal", "mean", "frame"), default="temporal")
    parser.add_argument("--device")
    args = parser.parse_args()
    print(
        dump_temporal_probs(
            args.features, args.out, args.checkpoint, fuse=args.fuse, device=args.device
        )
    )


if __name__ == "__main__":
    main()
