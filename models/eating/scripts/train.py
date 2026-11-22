"""Train MobileNetV3-Small on labelled WP2 frames."""

import argparse
import sys
from dataclasses import replace
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.config import load_train_config
from rtdms_eating.training.train import main as train


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "train.yaml")
    parser.add_argument("--name", help="Run directory name under the configured parent")
    parser.add_argument("--resume", type=Path, help="Path to the run's last.pt")
    parser.add_argument("--exclude-drivers-file", type=Path, help="One training driver per line")
    parser.add_argument("--epochs", type=int, help="Override the configured epoch limit")
    args = parser.parse_args()
    cfg = load_train_config(args.config)
    if args.epochs is not None:
        if args.epochs < 1 or args.epochs < cfg.warmup_epochs:
            parser.error("--epochs must be positive and at least the warmup length")
        cfg = replace(cfg, epochs=args.epochs)
    if args.name:
        if Path(args.name).name != args.name or args.name in {".", ".."}:
            parser.error("--name must be a single directory name")
        cfg = replace(cfg, out_dir=cfg.out_dir.with_name(args.name))
    elif args.resume:
        cfg = replace(cfg, out_dir=args.resume.resolve().parent)
    excluded = frozenset()
    if args.exclude_drivers_file is not None:
        lines = args.exclude_drivers_file.read_text(encoding="utf-8-sig").splitlines()
        excluded = frozenset(line.strip() for line in lines if line.strip())
        if not excluded:
            parser.error("--exclude-drivers-file must list at least one driver")
    print(train(cfg, args.resume, exclude_drivers=excluded))


if __name__ == "__main__":
    main()
