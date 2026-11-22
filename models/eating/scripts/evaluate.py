"""Score labelled frames or dump stream probabilities for temporal scoring."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.training.evaluate import dump_probs, evaluate


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--root", type=Path, help="Crop root (default: each manifest's directory)")
    parser.add_argument("--out", type=Path)
    parser.add_argument(
        "--dump-probs", action="store_true", help="Export every row, including UNLABELLED"
    )
    args = parser.parse_args()
    if args.dump_probs:
        dump_probs(args.checkpoint, args.manifest, args.out, root=args.root)
    elif len(args.manifest) == 1:
        evaluate(args.checkpoint, args.manifest[0], args.out, root=args.root)
    else:
        parser.error("Multiple --manifest arguments require --dump-probs")


if __name__ == "__main__":
    main()
