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
    args = parser.parse_args()
    cfg = load_train_config(args.config)
    if args.name:
        if Path(args.name).name != args.name or args.name in {".", ".."}:
            parser.error("--name must be a single directory name")
        cfg = replace(cfg, out_dir=cfg.out_dir.with_name(args.name))
    elif args.resume:
        cfg = replace(cfg, out_dir=args.resume.resolve().parent)
    print(train(cfg, args.resume))


if __name__ == "__main__":
    main()
