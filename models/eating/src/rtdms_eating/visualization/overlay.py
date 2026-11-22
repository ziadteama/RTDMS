"""OpenCV status overlay shared by the live applications."""

from dataclasses import dataclass

import cv2

from rtdms_eating.datasets.preprocessing import Image, PixelBox
from rtdms_eating.inference.temporal_filter import ACTIVITIES


@dataclass(frozen=True)
class OverlayInfo:
    camera_label: str
    device: str
    threads: int
    enabled_activities: tuple[str, ...] = ACTIVITIES


@dataclass(frozen=True)
class Metrics:
    loop_fps: float | None = None
    inference_fps: float | None = None
    model_ms: float | None = None
    latency_ms: float | None = None
    camera_connected: bool = False


def format_metric(value: float | None) -> str:
    return "--" if value is None else f"{value:.1f}"


def draw_overlay(
    image_bgr_or_gray: Image,
    state: str,
    confidence: float | None,
    metrics: Metrics | None,
    roi_box: PixelBox | None,
    info: OverlayInfo,
) -> Image:
    image = (
        cv2.cvtColor(image_bgr_or_gray, cv2.COLOR_GRAY2BGR)
        if image_bgr_or_gray.ndim == 2
        else image_bgr_or_gray.copy()
    )
    metrics = metrics or Metrics()
    color = {
        "NORMAL": (70, 235, 70),
        "EATING": (0, 170, 255),
        "DRINKING": (255, 235, 0),
        "UNCERTAIN": (185, 185, 185),
    }[state]
    if roi_box is not None:
        x0, y0, x1, y1 = roi_box
        cv2.rectangle(image, (x0, y0), (x1 - 1, y1 - 1), color, 2)

    confidence_text = "--" if confidence is None else f"{confidence:.1%}"
    lines = [
        "RTDMS - LIVE DRIVER MONITORING",
        f"Camera: {info.camera_label}",
        f"Device: {info.device}",
        f"Inference: CPU Only (ONNX Runtime, {info.threads} threads)",
        f"Activity: {state}",
        f"Confidence: {confidence_text}",
        f"Inference FPS: {format_metric(metrics.inference_fps)}",
        f"Model ms: {format_metric(metrics.model_ms)}",
        f"End-to-end latency ms: {format_metric(metrics.latency_ms)}",
        f"Camera: {'Connected' if metrics.camera_connected else 'Disconnected'}",
    ]
    if "EATING" not in info.enabled_activities:
        lines.append("EATING: disabled (not validated)")
    height, width = image.shape[:2]
    scale = min(width / 1280, height / 430) * 0.7
    font = cv2.FONT_HERSHEY_SIMPLEX
    step = max(2, round(36 * scale))
    inset = max(2, step // 2)
    thickness = max(1, round(2 * scale))
    for i, line in enumerate(lines):
        origin = (inset, (i + 1) * step)
        tint = color if i == 4 else (245, 245, 245)
        cv2.putText(image, line, origin, font, scale, (0, 0, 0), thickness + 2, cv2.LINE_AA)
        cv2.putText(image, line, origin, font, scale, tint, thickness, cv2.LINE_AA)
    return image
