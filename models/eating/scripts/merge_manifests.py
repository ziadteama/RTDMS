"""Merge extracted dataset manifests while leaving their crop files in place."""

import argparse
import sys
from collections.abc import Iterator
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.datasets.prepare_data import FRAME_FIELDS, SEGMENT_FIELDS, read_csv, write_csv

MANIFESTS = ("frames_train", "frames_val", "streams_val", "streams_test", "segments")
SOURCES = ("syndd", "dad", "eatsense", "ebdd", "driveandact", "dna_mirror")


def _rows(roots: list[Path], name: str, fields: list[str]) -> Iterator[dict]:
    for root in roots:
        for row in read_csv(root / f"{name}.csv"):
            source = row.get("source") or row["driver"].split("_", 1)[0]
            if source not in SOURCES:
                raise ValueError(f"{root}/{name}.csv: unknown source {source!r}")
            row["source"] = source
            if name != "segments":
                row["root"] = str(root / (row.get("root") or ""))
            yield {field: row.get(field, "") for field in fields}


def merge_manifests(roots: list[Path], out_root: Path) -> None:
    roots = [root.resolve() for root in roots]
    out_root = out_root.resolve()
    if len(roots) < 2 or len(set(roots)) != len(roots) or out_root in roots:
        raise ValueError("Supply at least two distinct input roots and a separate output root")
    out_root.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(dir=out_root) as temporary:
        staged = Path(temporary)
        for name in MANIFESTS:
            fields = SEGMENT_FIELDS if name == "segments" else [*FRAME_FIELDS, "root"]
            write_csv(staged / f"{name}.csv", fields, _rows(roots, name, fields))
        for name in MANIFESTS:
            (staged / f"{name}.csv").replace(out_root / f"{name}.csv")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--inputs", nargs="+", type=Path, required=True, metavar="ROOT")
    parser.add_argument("--out-root", type=Path, required=True)
    args = parser.parse_args()
    try:
        merge_manifests(args.inputs, args.out_root)
    except (KeyError, OSError, ValueError) as exc:
        parser.error(str(exc))


if __name__ == "__main__":
    main()
