"""Shared argument handling and source selection for the live entry points."""

import argparse
import os
from dataclasses import replace
from pathlib import Path

from rtdms_eating.config import CameraConfig, load_camera_config, load_inference_config
from rtdms_eating.inference.camera_base import Camera, SyntheticCamera, VideoFileCamera

ROOT = Path(__file__).resolve().parents[3]


def add_source_arguments(parser: argparse.ArgumentParser, sources: tuple[str, ...]) -> None:
    parser.add_argument("--camera-config", type=Path, default=ROOT / "configs/camera.yaml")
    parser.add_argument("--inference-config", type=Path, default=ROOT / "configs/inference.yaml")
    parser.add_argument("--source", choices=sources)
    parser.add_argument("--video", type=Path, help="Video file for --source video")
    parser.add_argument("--index", type=int, help="Override the webcam or CSI camera index")
    if "webcam" in sources:
        parser.add_argument("--mjpg", action="store_true", help="Request MJPG from the webcam")


def build_camera(
    parser: argparse.ArgumentParser,
    args: argparse.Namespace,
    cfg: CameraConfig,
    source: str,
    *,
    realtime_video: bool = False,
) -> tuple[Camera, str]:
    if args.index is not None and args.index < 0:
        parser.error("--index must be nonnegative")
    if source == "video":
        path = args.video or cfg.video_path
        if path is None:
            parser.error("--source video requires --video or a configured video_path")
        return VideoFileCamera(path, realtime=realtime_video), "Video replay"
    if source == "synthetic":
        return SyntheticCamera(cfg.width, cfg.height, fps=cfg.fps), "Synthetic frames"
    if source == "webcam":
        from rtdms_eating.inference.camera_webcam import WebcamCamera

        index = cfg.webcam_index if args.index is None else args.index
        return (
            WebcamCamera(index, cfg.width, cfg.height, cfg.fps, mjpg=args.mjpg),
            "Webcam (software test only - not IR)",
        )

    from rtdms_eating.inference.camera_pi import Picamera2Camera

    return (
        Picamera2Camera(
            cfg.width, cfg.height, cfg.fps, cfg.picamera2_controls, camera_num=args.index or 0
        ),
        "IR CSI Camera (Picamera2)",
    )


def have_display() -> bool:
    return bool(os.environ.get("DISPLAY") or os.environ.get("WAYLAND_DISPLAY"))


def main(default_source: str, auto_headless: bool, argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description="Run the RTDMS eating recognizer on CPU")
    add_source_arguments(parser, (default_source, "video", "synthetic"))
    parser.add_argument("--model", type=Path)
    parser.add_argument(
        "--no-realtime", action="store_true", help="Replay video as fast as possible"
    )
    display = parser.add_mutually_exclusive_group()
    display.add_argument("--headless", dest="display", action="store_false")
    display.add_argument("--display", dest="display", action="store_true")
    parser.set_defaults(display=not auto_headless or have_display())
    parser.add_argument("--log", type=Path, default=Path(f"runs/{default_source}.jsonl"))
    parser.add_argument("--max-seconds", type=float)
    parser.add_argument("--status-every-s", type=float, default=5.0)
    parser.add_argument("--threads", type=int)
    args = parser.parse_args(argv)
    if args.threads is not None and args.threads <= 0:
        parser.error("--threads must be positive")

    from rtdms_eating.inference.app import AppConfig, run
    from rtdms_eating.inference.predictor import OnnxPredictor
    from rtdms_eating.inference.temporal_filter import TemporalFilter
    from rtdms_eating.logging_utils import setup_logging

    logger = setup_logging()
    if default_source == "webcam":
        logger.info("WEBCAM SOFTWARE TEST ONLY - webcam results do not validate NIR accuracy.")
    config = load_camera_config(args.camera_config)
    inference = load_inference_config(args.inference_config)
    inference = replace(
        inference,
        model_path=args.model or inference.model_path,
        intra_op_threads=args.threads or inference.intra_op_threads,
        ort_providers=("CPUExecutionProvider",),
    )
    camera, label = build_camera(
        parser, args, config, args.source or default_source, realtime_video=not args.no_realtime
    )
    run(
        camera,
        OnnxPredictor.from_config(inference),
        TemporalFilter(inference.temporal),
        AppConfig(config, inference, label),
        args.display,
        args.log,
        args.max_seconds,
        args.status_every_s,
    )
