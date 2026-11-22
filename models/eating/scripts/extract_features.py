"""Extract MobileNet features and frame logits into one cache per manifest."""

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.training.features import extract_features


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--checkpoint", type=Path)
    mode.add_argument("--oof", type=Path, help="Directory of held-out driver lists")
    parser.add_argument("--fold-checkpoint", action="append", default=[], metavar="K=PATH")
    parser.add_argument("--manifest", type=Path, action="append", required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--root", type=Path)
    parser.add_argument("--batch-size", type=int, default=128)
    parser.add_argument("--workers", type=int, default=4)
    parser.add_argument("--device", default="cuda")
    args = parser.parse_args()
    if args.oof and len(args.manifest) != 1:
        parser.error("--oof takes one TRAIN manifest")
    if bool(args.oof) != bool(args.fold_checkpoint):
        parser.error("--oof and --fold-checkpoint must be used together")
    fold_checkpoints = {}
    for entry in args.fold_checkpoint:
        key, _, path = entry.partition("=")
        if not key.isdecimal() or not path or int(key) in fold_checkpoints:
            parser.error(f"Expected a unique fold checkpoint as K=PATH, got {entry!r}")
        fold_checkpoints[int(key)] = Path(path)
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
                oof=args.oof,
                fold_checkpoints=fold_checkpoints,
            )
        )


if __name__ == "__main__":
    main()
