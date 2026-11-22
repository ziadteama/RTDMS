"""Resolve crops in standalone and merged frame manifests."""

from pathlib import Path


def crop_path(row: dict[str, str], out_root: Path) -> Path:
    root = row.get("root")
    return (out_root / root if root else out_root) / row["path"]
