"""Shared real-time inference, state transitions and runtime measurements."""

import json
import logging
import os
import platform
import signal
from collections import deque
from contextlib import ExitStack
from dataclasses import asdict, dataclass, replace
from datetime import UTC, datetime
from math import expm1, isfinite
from pathlib import Path
from threading import current_thread, main_thread
from time import perf_counter, sleep
from types import FrameType

import cv2
import numpy as np

from rtdms_eating.config import CameraConfig, InferenceConfig
from rtdms_eating.datasets.preprocessing import (
    Undistorter,
    compute_roi,
    frame_quality,
    preprocess,
    to_gray,
)
from rtdms_eating.inference.camera_base import Camera, VideoFileCamera
from rtdms_eating.inference.predictor import OnnxPredictor
from rtdms_eating.inference.temporal_filter import FilterOutput, TemporalFilter
from rtdms_eating.inference.temporal_predictor import TemporalPredictor
from rtdms_eating.visualization.overlay import Metrics, OverlayInfo, draw_overlay, format_metric

LOG = logging.getLogger(__name__)


@dataclass(frozen=True)
class AppConfig:
    camera: CameraConfig
    inference: InferenceConfig
    camera_label: str


@dataclass
class _FrameRate:
    last: float | None = None
    value: float | None = None

    def tick(self, now: float) -> None:
        if self.last is not None:
            dt = now - self.last
            if dt > 0:
                rate = 1 / dt
                self.value = (
                    rate if self.value is None else self.value - expm1(-dt) * (rate - self.value)
                )
        self.last = now

    def current(self, now: float) -> float | None:
        if self.last is None or now - self.last > 1:
            return None
        return self.value


def _device_name() -> str:
    try:
        return Path("/proc/device-tree/model").read_text(encoding="utf-8").rstrip("\0\n")
    except OSError:
        return platform.node() or platform.machine()


def _rss_bytes() -> int | None:
    try:
        import psutil
    except ImportError:
        pass
    else:
        try:
            return psutil.Process().memory_info().rss
        except (psutil.Error, OSError):
            pass
    try:
        pages = int(Path("/proc/self/statm").read_text().split()[1])
        return pages * os.sysconf("SC_PAGE_SIZE")
    except (OSError, AttributeError, ValueError, IndexError):
        return None


def run(
    camera: Camera,
    predictor: OnnxPredictor,
    filter: TemporalFilter,
    cfg: AppConfig,
    display: bool,
    log_path: str | Path | None = None,
    max_seconds: float | None = None,
    status_every_s: float = 5.0,
) -> None:
    if not isfinite(status_every_s) or status_every_s <= 0:
        raise ValueError("status_every_s must be finite and positive")
    if max_seconds is not None and (not isfinite(max_seconds) or max_seconds <= 0):
        raise ValueError("max_seconds must be finite and positive")

    cv2.setNumThreads(1)
    roi = replace(cfg.camera.roi, mode=cfg.inference.roi_mode)
    inference = cfg.inference
    temporal = None
    temporal_cfg = inference.temporal_model
    if temporal_cfg.enabled:
        if temporal_cfg.model_path is None or not predictor.has_features:
            raise ValueError("Temporal inference requires a head and frame ONNX with features")
        temporal = TemporalPredictor(temporal_cfg.model_path)
        frame_sha = (predictor.metadata or {}).get("source_checkpoint_sha256")
        head_sha = temporal.metadata.get("frame_checkpoint_sha256")
        if head_sha is not None and frame_sha != head_sha:
            raise ValueError("Frame and temporal ONNX exports use different frame checkpoints")
    info = OverlayInfo(
        cfg.camera_label,
        _device_name(),
        inference.intra_op_threads,
        filter.params.enabled_activities,
    )
    latencies: deque[float] = deque(maxlen=4096)
    loop_rate, inference_rate = _FrameRate(), _FrameRate()
    model_ms = latency_ms = capture_latency_ms = host_latency_ms = None
    unchanged = dropped = next_index = 0
    last_idle = last_filter = last_capture = float("-inf")
    out: FilterOutput | None = None
    stopped = False
    undistorter = None
    calibration_shape = None
    preview = roi_box = None

    def request_stop(_signum: int, _frame: FrameType | None) -> None:
        nonlocal stopped
        stopped = True

    with ExitStack() as stack:
        log = None
        if log_path is not None:
            path = Path(log_path)
            path.parent.mkdir(parents=True, exist_ok=True)
            log = stack.enter_context(path.open("a", encoding="utf-8", buffering=1))

        def record(kind: str, t: float, **fields: object) -> None:
            if log is not None:
                row = {"type": kind, "timestamp": datetime.now(UTC).isoformat(), "t": t}
                log.write(json.dumps({**row, **fields}) + "\n")

        if current_thread() is main_thread():
            for sig in (signal.SIGINT, signal.SIGTERM):
                previous = signal.signal(sig, request_stop)
                stack.callback(signal.signal, sig, previous)
        if display:
            stack.callback(cv2.destroyAllWindows)
        stack.callback(camera.stop)
        camera.start()

        start = perf_counter()
        next_status = start + status_every_s
        deadline = start + max_seconds if max_seconds is not None else float("inf")
        while not stopped:
            now = perf_counter()
            expired = now >= deadline
            frame = None if expired else camera.read()
            eof = frame is None and isinstance(camera, VideoFileCamera) and not camera.is_connected
            updated = False
            if frame is None:
                unchanged += int(not expired)
                # Missing evidence interrupts activity dwell. Allow normal capture gaps.
                if now - last_idle >= 0.1 and now - last_capture > filter.params.stale_s:
                    out = filter.update(now, None)
                    last_idle = last_filter = now
                    updated = True
            else:
                dropped += max(0, frame.index - next_index)
                next_index = frame.index + 1
                if frame.t_capture <= last_filter:
                    dropped += 1
                    continue
                last_capture = frame.t_capture
                gray = to_gray(frame.image)
                if calibration_shape is None:
                    calibration_shape = gray.shape
                    undistorter = Undistorter.from_config(cfg.camera.calibration, gray.shape)
                if undistorter is not None:
                    gray = undistorter.apply(gray)
                quality = frame_quality(
                    gray, cfg.camera.quality.min_mean, cfg.camera.quality.min_std
                )
                probs = None
                model_ms = None
                if quality.ok:
                    tensor, roi_box = preprocess(
                        gray, roi, inference.input_size, inference.mean, inference.std
                    )
                    if temporal is None:
                        probs, model_ms = predictor.predict(tensor)
                    else:
                        frame_probs, feature, model_ms = predictor.predict_with_features(tensor)
                        started = perf_counter()
                        probs = temporal.update(frame.t_capture, feature)
                        model_ms += (perf_counter() - started) * 1000
                        if probs is not None and temporal_cfg.fusion == "mean":
                            probs = (probs + frame_probs) * 0.5
                    inference_rate.tick(perf_counter())
                elif display:
                    roi_box = compute_roi(gray.shape, roi)
                if temporal is not None and not quality.ok:
                    temporal.update(frame.t_capture, None)
                out = filter.update(frame.t_capture, probs, quality.ok)
                last_filter = frame.t_capture
                measured = perf_counter()
                capture_latency_ms = frame.capture_latency_ms
                host_latency_ms = (measured - frame.t_capture) * 1000
                latency_ms = host_latency_ms + (capture_latency_ms or 0)
                latencies.append(latency_ms)
                loop_rate.tick(measured)
                updated = True
                if display:
                    preview = gray if undistorter is not None else frame.image

            if updated and out is not None and out.transition is not None:
                event = asdict(out.transition)
                record("transition", event.pop("t"), **event)

            now = perf_counter()
            report = eof or now >= next_status or now >= deadline
            if report or (display and updated):
                fresh = loop_rate.last is not None and now - loop_rate.last <= 1
                metrics = Metrics(
                    loop_rate.current(now),
                    inference_rate.current(now),
                    model_ms if fresh else None,
                    latency_ms if fresh else None,
                    camera.is_connected,
                )
            if report and out is not None:
                p50, p90 = (
                    np.percentile(latencies, [50, 90]).tolist() if latencies else (None, None)
                )
                state = out.state
                status = {
                    **asdict(metrics),
                    "state": state,
                    "confidence": out.confidence,
                    "capture_latency_ms": capture_latency_ms if fresh else None,
                    "host_latency_ms": host_latency_ms if fresh else None,
                    "latency_p50_ms": p50,
                    "latency_p90_ms": p90,
                    "rss_bytes": _rss_bytes(),
                    "dropped_frames": dropped,
                    "unchanged_reads": unchanged,
                }
                record("status", now, **status)
                if not display:
                    LOG.info(
                        "%s | loop FPS %s | inference FPS %s | model ms %s | "
                        "latency p50/p90 ms %s/%s | camera %s | RSS MiB %s | dropped %d | idle %d",
                        state,
                        format_metric(metrics.loop_fps),
                        format_metric(metrics.inference_fps),
                        format_metric(metrics.model_ms),
                        format_metric(p50),
                        format_metric(p90),
                        "connected" if metrics.camera_connected else "disconnected",
                        format_metric(status["rss_bytes"] / 2**20 if status["rss_bytes"] else None),
                        dropped,
                        unchanged,
                    )
                next_status = now + status_every_s
                latencies.clear()
                unchanged = dropped = 0
            if eof or expired or now >= deadline:
                break
            if display:
                if updated and out is not None:
                    if preview is None:
                        preview = np.zeros((cfg.camera.height, cfg.camera.width), dtype=np.uint8)
                    cv2.imshow(
                        "RTDMS",
                        draw_overlay(preview, out.state, out.confidence, metrics, roi_box, info),
                    )
                if cv2.waitKey(1) & 0xFF in (ord("q"), 27):
                    break
            if frame is None:
                sleep(0.002)
