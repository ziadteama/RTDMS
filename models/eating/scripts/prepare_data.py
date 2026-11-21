"""Prepare the eating dataset from the frozen IR split."""

import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.datasets.prepare_data import load_data_config, prepare
from rtdms_eating.logging_utils import setup_logging


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=ROOT / "configs" / "data.yaml")
    parser.add_argument("--only", choices=("segments", "train", "eval", "all"), default="all")
    parser.add_argument("--drivers", nargs="+", help="Limit output to these frozen split IDs")
    parser.add_argument("--limit-videos", type=int, help="Limit the number of recordings selected")
    parser.add_argument("--dry-run", action="store_true", help="Parse and report without decoding")
    args = parser.parse_args()
    if args.limit_videos is not None and args.limit_videos < 1:
        parser.error("--limit-videos must be positive")
    try:
        cfg = load_data_config(args.config)
        cfg.out_root.mkdir(parents=True, exist_ok=True)
        logger = setup_logging(log_file=cfg.out_root / "prepare.log")
        path = prepare(
            cfg,
            logger,
            args.only,
            set(args.drivers) if args.drivers else None,
            args.limit_videos,
            args.dry_run,
        )
    except (OSError, ValueError) as exc:
        parser.exit(1, f"{exc}\n")
    print(path)


if __name__ == "__main__":
    main()
