"""Measure ONNX Runtime CPU latency, preprocessing, and process memory on this host."""

import argparse
import ctypes
import json
import os
import platform
import shutil
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from time import perf_counter

import numpy as np
import onnxruntime as ort

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from rtdms_eating.config import load_camera_config, load_inference_config
from rtdms_eating.datasets.preprocessing import preprocess
from rtdms_eating.inference.predictor import INPUT_SIZE, OnnxPredictor


def _windows_memory() -> tuple[int | None, int | None]:
    from ctypes import wintypes

    class MemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("other", ctypes.c_size_t * 6),
        ]

    get_process = ctypes.windll.kernel32.GetCurrentProcess
    get_process.restype = wintypes.HANDLE
    get_memory = ctypes.windll.psapi.GetProcessMemoryInfo
    get_memory.argtypes = [wintypes.HANDLE, ctypes.POINTER(MemoryCounters), wintypes.DWORD]
    counters = MemoryCounters()
    counters.cb = ctypes.sizeof(counters)
    if get_memory(get_process(), ctypes.byref(counters), counters.cb):
        return counters.WorkingSetSize, counters.PeakWorkingSetSize
    return None, None


def _memory() -> dict[str, int | None]:
    rss = peak = None
    try:
        import psutil

        info = psutil.Process().memory_info()
        rss, peak = info.rss, getattr(info, "peak_wset", None)
    except (ImportError, OSError, RuntimeError):
        pass
    status = Path("/proc/self/status")
    if status.is_file():
        fields = dict(line.split(":", 1) for line in status.read_text().splitlines() if ":" in line)
        if rss is None and "VmRSS" in fields:
            rss = int(fields["VmRSS"].split()[0]) * 1024
        if "VmHWM" in fields:
            peak = int(fields["VmHWM"].split()[0]) * 1024
    if platform.system() == "Windows" and (rss is None or peak is None):
        try:
            windows_rss, windows_peak = _windows_memory()
            rss, peak = rss or windows_rss, peak or windows_peak
        except (AttributeError, OSError):
            pass
    if peak is None:
        try:
            import resource

            scale = 1 if platform.system() == "Darwin" else 1024
            peak = resource.getrusage(resource.RUSAGE_SELF).ru_maxrss * scale
        except (ImportError, OSError):
            pass
    return {"rss_bytes": rss, "peak_rss_bytes": peak}


def _throttle() -> dict:
    binary = shutil.which("vcgencmd")
    if binary is None:
        return {"mask": None, "detail": "vcgencmd unavailable"}
    try:
        result = subprocess.run(
            [binary, "get_throttled"], capture_output=True, text=True, timeout=5, check=True
        )
        return {"mask": int(result.stdout.strip().removeprefix("throttled="), 16)}
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        return {"mask": None, "detail": str(exc)}


def _host() -> dict:
    machine = platform.machine()
    try:
        device = Path("/proc/device-tree/model").read_bytes().rstrip(b"\x00").decode()
    except (OSError, UnicodeError):
        device = ""
    return {
        "label": f"{device or platform.system() + ' host'} ({machine})",
        "machine": machine,
        "processor": platform.processor(),
        "python": platform.python_version(),
        "onnxruntime": ort.__version__,
        "cpu_count": os.cpu_count(),
        "platform": platform.platform(),
    }


def _latency(times: list[float]) -> dict[str, float]:
    p50, p90, p99 = np.percentile(times, [50, 90, 99])
    mean = float(np.mean(times))
    return {
        "mean_ms": mean,
        "p50_ms": float(p50),
        "p90_ms": float(p90),
        "p99_ms": float(p99),
        "fps": 1000 / mean,
    }


def _resolution(value: str) -> tuple[int, int]:
    try:
        width, height = map(int, value.lower().split("x"))
        if min(width, height) > 0:
            return width, height
    except ValueError:
        pass
    raise argparse.ArgumentTypeError("Expected a positive WIDTHxHEIGHT resolution")


def benchmark(
    model: Path,
    out: Path,
    camera: Path,
    inference: Path,
    resolutions: list[tuple[int, int]],
    warmup: int,
    runs: int,
) -> dict:
    config = replace(load_inference_config(inference), model_path=model)
    roi = replace(load_camera_config(camera).roi, mode=config.roi_mode)
    tensor = np.zeros((3, INPUT_SIZE, INPUT_SIZE), dtype=np.float32)
    report = {
        "host": _host(),
        "model": str(model.resolve()),
        "model_bytes": model.stat().st_size,
        "warmup": warmup,
        "runs": runs,
        "throttle_before": _throttle(),
        "memory_before": _memory(),
        "threads": [],
    }
    for threads in (1, 2, 3, 4):
        rng = np.random.default_rng(42)
        before = _memory()
        predictor = OnnxPredictor.from_config(
            replace(
                config,
                intra_op_threads=threads,
                inter_op_threads=1,
                ort_providers=("CPUExecutionProvider",),
            )
        )
        after = _memory()
        for _ in range(warmup):
            predictor.predict(tensor)
        model_times = [predictor.predict(tensor)[1] for _ in range(runs)]
        pipelines = []
        for width, height in resolutions:
            for layout, shape in (("gray", (height, width)), ("BGR", (height, width, 3))):
                frame = rng.integers(0, 256, shape, dtype=np.uint8)
                prep_times, pipeline_times = [], []
                for index in range(warmup + runs):
                    start = perf_counter()
                    prepared, _ = preprocess(frame, roi, config.input_size, config.mean, config.std)
                    preprocessed = perf_counter()
                    predictor.predict(prepared)
                    finished = perf_counter()
                    if index >= warmup:
                        prep_times.append((preprocessed - start) * 1000)
                        pipeline_times.append((finished - start) * 1000)
                pipelines.append(
                    {
                        "resolution": f"{width}x{height}",
                        "layout": layout,
                        "preprocess": _latency(prep_times),
                        "end_to_end": _latency(pipeline_times),
                    }
                )
                del frame
        report["threads"].append(
            {
                "threads": threads,
                "model_only": _latency(model_times),
                "before_load": before,
                "after_load": after,
                "pipeline": pipelines,
            }
        )
        del predictor
    report["memory_final"] = _memory()
    report["throttle_after"] = _throttle()
    masks = [report[f"throttle_{phase}"]["mask"] for phase in ("before", "after")]
    report["valid"] = not any(masks)
    out.mkdir(parents=True, exist_ok=True)
    _write_report(out, report)
    return report


def _memory_value(value: int | None) -> str:
    return "n/a" if value is None else f"{value / 2**20:.2f}"


def _write_report(out: Path, report: dict) -> None:
    (out / "benchmark.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    host = report["host"]
    lines = [
        f"# CPU benchmark on {host['label']}",
        "",
        f"- Platform: {host['platform']}",
        f"- Processor: {host['processor'] or 'n/a'}, logical CPUs: {host['cpu_count'] or 'n/a'}",
        f"- Python {host['python']}, ONNX Runtime {host['onnxruntime']}",
        f"- Model: {report['model']} ({report['model_bytes']:,} bytes)",
        f"- Warm-up: {report['warmup']} runs. Measured: {report['runs']} runs per case.",
        f"- Process peak RSS: {_memory_value(report['memory_final']['peak_rss_bytes'])} MiB",
    ]
    for phase in ("before", "after"):
        reading = report[f"throttle_{phase}"]
        mask = reading["mask"]
        detail = reading.get("detail", "") if mask is None else f"{mask:#x}"
        lines.append(f"- Throttle {phase}: {detail}")
    if not report["valid"]:
        lines += ["", "**Invalid results. A throttle reading has a non-zero mask.**"]
    lines += [
        "",
        "## Model only",
        "",
        "| Threads | Mean ms | P50 ms | P90 ms | P99 ms | FPS | RSS before/after load (MiB) |",
        "| ---: | ---: | ---: | ---: | ---: | ---: | --- |",
    ]
    for row in report["threads"]:
        stats = row["model_only"]
        latency = " | ".join(
            f"{stats[key]:.3f}" for key in ("mean_ms", "p50_ms", "p90_ms", "p99_ms")
        )
        before = _memory_value(row["before_load"]["rss_bytes"])
        after = _memory_value(row["after_load"]["rss_bytes"])
        lines.append(f"| {row['threads']} | {latency} | {stats['fps']:.2f} | {before} / {after} |")
    lines += [
        "",
        "## Synthetic frame preprocessing and inference",
        "",
        "| Threads | Frame | Layout | Mean preprocessing ms | Mean end-to-end ms | End-to-end FPS |",
        "| ---: | --- | --- | ---: | ---: | ---: |",
    ]
    for row in report["threads"]:
        for case in row["pipeline"]:
            prep, full = case["preprocess"], case["end_to_end"]
            lines.append(
                f"| {row['threads']} | {case['resolution']} | {case['layout']} | "
                f"{prep['mean_ms']:.3f} | {full['mean_ms']:.3f} | {full['fps']:.2f} |"
            )
    (out / "benchmark.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", type=Path, required=True)
    parser.add_argument("--out-dir", type=Path, help="Report directory (default model directory)")
    parser.add_argument("--camera-config", type=Path, default=ROOT / "configs" / "camera.yaml")
    parser.add_argument(
        "--inference-config", type=Path, default=ROOT / "configs" / "inference.yaml"
    )
    parser.add_argument("--resolution", type=_resolution, action="append")
    parser.add_argument("--warmup", type=int, default=20)
    parser.add_argument("--runs", type=int, default=300)
    args = parser.parse_args()
    if args.warmup < 0 or args.runs < 1:
        parser.error("Expected non-negative warmup and positive run count")
    if not args.model.is_file():
        parser.error(f"ONNX model file not found: {args.model}")
    out = args.out_dir or args.model.parent
    benchmark(
        args.model,
        out,
        args.camera_config,
        args.inference_config,
        args.resolution or [(1280, 720), (1920, 1080)],
        args.warmup,
        args.runs,
    )
    print(f"Wrote {out / 'benchmark.md'}")


if __name__ == "__main__":
    main()
