"""Calibrate the driver ROI against the same rectified view used for inference."""

import argparse
import json
import re
import shutil
import sys
from dataclasses import replace
from pathlib import Path
from tempfile import NamedTemporaryFile
from time import perf_counter, sleep

import cv2
import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from rtdms_eating.config import (
    CameraConfig,
    InferenceConfig,
    load_camera_config,
    load_inference_config,
)
from rtdms_eating.datasets.preprocessing import (
    Image,
    RoiConfig,
    Undistorter,
    compute_roi,
    crop_and_resize,
    to_gray,
)
from rtdms_eating.inference.camera_base import Camera
from rtdms_eating.inference.cli import add_source_arguments, build_camera, have_display
from rtdms_eating.logging_utils import setup_logging

Box = tuple[float, float, float, float]


def stored_box(box: Box, rhd: bool) -> Box:
    x0, y0, x1, y1 = box
    if not (0 <= x0 < x1 <= 1 and 0 <= y0 < y1 <= 1):
        raise ValueError("box must be ordered as x0 y0 x1 y1 in [0, 1]")
    return (1 - x1, y0, 1 - x0, y1) if rhd else box


def rewrite_box(path: Path, box: Box) -> Path:
    box = stored_box(box, rhd=False)
    original = path.read_bytes().decode("utf-8")
    roi = re.search(
        r"(?m)^\ufeff?roi:[ \t]*(?:#[^\r\n]*)?\r?\n((?:[ \t][^\n]*\n?|\r?\n|#[^\n]*\n?)*)", original
    )
    if roi is None:
        raise ValueError("expected a top-level roi block")
    # Match only an immediate child of roi, using the first key's indentation.
    child = re.search(r"(?m)^([ \t]+)[\w-]+:", roi[1])
    if child is None:
        raise ValueError("roi has no child keys")
    pattern = re.compile(
        rf"(?m)^({re.escape(child[1])}box:[ \t]*)\[[^\r\n\]]*\]([ \t]*(?:#[^\r\n]*)?)(?=\r?$)"
    )
    body, count = pattern.subn(lambda m: m[1] + json.dumps(box) + m[2], roi[1])
    if count != 1:
        raise ValueError("expected one single-line box: [x0, y0, x1, y1] inside roi")
    revised = original[: roi.start(1)] + body + original[roi.end(1) :]
    backup = path.with_suffix(path.suffix + ".bak")
    shutil.copy2(path, backup)
    with NamedTemporaryFile(dir=path.parent, delete=False) as file:
        staged = Path(file.name)
        file.write(revised.encode("utf-8"))
    try:
        shutil.copymode(path, staged)
        staged.replace(path)
    finally:
        staged.unlink(missing_ok=True)
    return backup


def grid_snapshot(gray: Image) -> Image:
    image = cv2.cvtColor(gray, cv2.COLOR_GRAY2BGR)
    height, width = gray.shape
    color = (0, 225, 255)
    for i in range(11):
        x, y = round(i * (width - 1) / 10), round(i * (height - 1) / 10)
        cv2.line(image, (x, 0), (x, height - 1), color, 1)
        cv2.line(image, (0, y), (width - 1, y), color, 1)
        label = f"{i * 10}%"
        cv2.putText(image, label, (min(x + 2, width - 34), 14), 0, 0.38, color, 1)
        if i:
            cv2.putText(image, label, (2, min(y + 14, height - 2)), 0, 0.38, color, 1)
    return image


def roi_preview(gray: Image, roi: RoiConfig, config: InferenceConfig) -> Image:
    crop_box = compute_roi(gray.shape, replace(roi, mode="static"))
    input_roi = replace(roi, mode=config.roi_mode)
    input_box = compute_roi(gray.shape, input_roi)
    size = config.input_size
    crop = crop_and_resize(gray, crop_box, size, letterbox=True)
    pixels = crop_and_resize(gray, input_box, size, letterbox=input_roi.mode == "full")
    panel = cv2.copyMakeBorder(np.hstack((crop, pixels)), 28, 0, 0, 0, cv2.BORDER_CONSTANT)
    cv2.putText(panel, "Driver crop", (5, 20), 0, 0.5, 255, 1)
    cv2.putText(panel, f"Model input {size}x{size}", (size + 5, 20), 0, 0.5, 255, 1)
    return panel


def grab_gray(camera: Camera, cfg: CameraConfig) -> Image:
    with camera:
        deadline = perf_counter() + 5
        while perf_counter() < deadline:
            frame = camera.read()
            if frame is not None:
                gray = to_gray(frame.image)
                undistorter = Undistorter.from_config(cfg.calibration, gray.shape)
                return gray if undistorter is None else undistorter.apply(gray)
            sleep(0.01)
    raise OSError("no camera frame received within 5 seconds")


def write_image(path: Path, image: Image) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if not cv2.imwrite(str(path), image):
        raise OSError(f"could not write {path}")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    add_source_arguments(parser, ("webcam", "picamera2", "video", "synthetic"))
    parser.add_argument("--headless", action="store_true")
    parser.add_argument("--snapshot", type=Path, help="Save the frame with a labelled 10% grid")
    parser.add_argument(
        "--box",
        nargs=4,
        type=float,
        metavar=("X0", "Y0", "X1", "Y1"),
        help="Normalized coordinates as seen in the snapshot",
    )
    parser.add_argument("--preview", type=Path, help="Save crop and model input side by side")
    parser.add_argument("--write", action="store_true", help="Apply --box in headless mode")
    args = parser.parse_args(argv)
    headless = args.headless or bool(args.snapshot or args.box or args.preview or args.write)
    headless = headless or (sys.platform.startswith("linux") and not have_display())
    if headless and not (args.snapshot or args.preview or args.write):
        parser.error("headless mode requires --snapshot, --preview or --write")
    if (args.preview or args.write) and args.box is None:
        parser.error("--preview and --write require --box")

    logger = setup_logging()
    cfg = load_camera_config(args.camera_config)
    inference = load_inference_config(args.inference_config)
    box = stored_box(tuple(args.box), cfg.roi.rhd) if args.box is not None else None
    camera, _ = build_camera(parser, args, cfg, args.source or cfg.source)
    gray = grab_gray(camera, cfg)
    if headless:
        if args.snapshot:
            write_image(args.snapshot, grid_snapshot(gray))
        if args.preview and box is not None:
            write_image(args.preview, roi_preview(gray, replace(cfg.roi, box=box), inference))
        apply = args.write
    else:
        try:
            x, y, w, h = cv2.selectROI("Select driver box", gray, showCrosshair=True)
            if w == 0 or h == 0:
                return
            height, width = gray.shape
            box = stored_box(
                (x / width, y / height, (x + w) / width, (y + h) / height), cfg.roi.rhd
            )
            cv2.imshow(
                "ROI preview (Enter to write, any other key cancels)",
                roi_preview(gray, replace(cfg.roi, box=box), inference),
            )
            apply = cv2.waitKey(0) & 0xFF in (10, 13)
        finally:
            cv2.destroyAllWindows()
    if apply and box is not None:
        backup = rewrite_box(args.camera_config, box)
        logger.info("Saved LHD-convention ROI to %s (backup %s)", args.camera_config, backup)


if __name__ == "__main__":
    main()
