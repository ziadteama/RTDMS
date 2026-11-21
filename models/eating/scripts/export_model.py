"""Export a MobileNetV3-Small checkpoint and verify CPU logit parity."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.models.export import export_model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--dynamic-batch", action="store_true")
    parser.add_argument("--with-features", action="store_true")
    parser.add_argument("--samples", type=int, default=8, help="Number of random parity inputs")
    parser.add_argument(
        "--crop", type=Path, action="append", help="Use real 224x224 crops for parity"
    )
    args = parser.parse_args()
    report = export_model(
        args.checkpoint,
        args.out,
        dynamic_batch=args.dynamic_batch,
        with_features=args.with_features,
        samples=args.samples,
        crops=tuple(args.crop or ()),
    )
    print(f"{args.out}: {report['parity']}")


if __name__ == "__main__":
    main()
