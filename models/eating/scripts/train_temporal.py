"""Train the GRU head on cached frame features."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.training.temporal_train import train_temporal


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--config", type=Path, default=Path(__file__).resolve().parents[1] / "configs/temporal.yaml"
    )
    parser.add_argument("--resume", type=Path)
    parser.add_argument("--device", help="Override automatic CUDA/CPU selection")
    args = parser.parse_args()
    print(train_temporal(args.config, resume=args.resume, device=args.device))


if __name__ == "__main__":
    main()
