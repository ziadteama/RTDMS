"""Extract MobileNet features and frame logits into one cache per manifest."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.training.features import extract_features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--checkpoint", type=Path, required=True)
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    if len({path.stem.casefold() for path in args.manifest}) != len(args.manifest):
        parser.error("Manifest stems must be unique")
    for path in args.manifest:
        print(
            extract_features(
                args.checkpoint,
                path,
                args.out / path.stem,
                root=args.root,
                batch_size=args.batch_size,
                workers=args.workers,
                device=args.device,
            )
        )


if __name__ == "__main__":
    main()
