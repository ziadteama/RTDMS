"""Quantize using train crops and report FP32 and INT8 accuracy."""

import argparse
import sys
from pathlib import Path

from onnxruntime.quantization import CalibrationMethod

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.models.quantize import quantize_model


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out", type=Path, default=Path("artifacts/eating_int8.onnx"))
    parser.add_argument("--data-root", type=Path, required=True)
    parser.add_argument(
        "--manifest", type=Path, help="Labelled evaluation CSV (default frames_val.csv)"
    )
    parser.add_argument(
        "--root", type=Path, help="Evaluation crop root (default: manifest directory)"
    )
    parser.add_argument("--samples", type=int, default=300)
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--threads", type=int, default=3)
    parser.add_argument("--method", choices=("MinMax", "Entropy", "Percentile"), default="MinMax")
    parser.add_argument("--limit", type=int, help="Evaluate only the first N labelled rows")
    args = parser.parse_args()
    quantize_model(
        args.model,
        args.out,
        args.data_root,
        manifest=args.manifest,
        root=args.root,
        samples=args.samples,
        seed=args.seed,
        method=CalibrationMethod[args.method],
        limit=args.limit,
        threads=args.threads,
    )
    print(f"Wrote {args.out} and {args.out.parent / 'quant_report.md'}")


if __name__ == "__main__":
    main()
