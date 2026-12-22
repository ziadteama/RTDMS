from __future__ import annotations

import threading
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from unittest.mock import patch

from conftest import Clock

from rtdms_pi.config import RuntimeConfig
from rtdms_pi.health_log import FIELDS, HealthLog
from rtdms_pi.sources import HANG_S, MAX_FAILURES, FrameResult, StreamPipelineSource


class Shared:
    def __init__(self) -> None:
        self.cond = threading.Condition()
        self.running = True
        self.status = {"face": False}


def start(pipeline: Any, on_frame: Any, clock: Clock, fatal: Any) -> StreamPipelineSource:
    module = SimpleNamespace(Shared=Shared, pipeline_loop=pipeline, parse_args=lambda a: a)
    with patch("rtdms_pi.sources.importlib.import_module", return_value=module):
        source = StreamPipelineSource(RuntimeConfig(), clock, on_fatal=fatal, retry_s=0.001)
        source.start(on_frame)
    return source


def test_dead_pipeline_is_reported_and_restarted(clock: Clock) -> None:
    runs: list[int] = []
    seen: list[FrameResult] = []
    fatal: list[str] = []
    back = threading.Event()

    def pipeline(args: object, shared: Any) -> None:
        runs.append(1)
        shared.status = {"face": True, "fps": 20}
        if len(runs) == 1:
            shared.running = False  # what the real loop does on its way out
            raise RuntimeError("camera ribbon")
        back.set()
        with shared.cond:
            while shared.running:
                shared.cond.wait(timeout=1)

    source = start(pipeline, seen.append, clock, fatal.append)
    try:
        assert back.wait(2)
        assert [f.camera_ok for f in seen] == [True, False, True]  # the phone sees the gap
        assert source.shared.running and not fatal
    finally:
        source.stop()
    assert source._thread is not None and not source._thread.is_alive() and len(runs) == 2


def test_camera_that_never_starts_ends_the_process(clock: Clock) -> None:
    done = threading.Event()
    fatal: list[str] = []
    runs: list[int] = []

    def pipeline(args: object, shared: Any) -> None:
        runs.append(1)
        raise RuntimeError("no camera")

    source = start(pipeline, lambda f: None, clock, lambda why: (fatal.append(why), done.set()))
    assert done.wait(2)
    source.stop()
    assert len(runs) == MAX_FAILURES and len(fatal) == 1


def test_hang_is_fatal_but_a_working_or_restarting_pipeline_is_not(clock: Clock) -> None:
    fatal: list[str] = []
    source = StreamPipelineSource(RuntimeConfig(), clock, on_fatal=fatal.append)
    source.check_hang()  # not running (or waiting to restart)
    source._beat = clock()
    clock.advance(HANG_S)
    source.check_hang()
    assert not fatal
    clock.advance(1)
    source.check_hang()
    assert len(fatal) == 1


def test_health_log_appends_and_rotates(tmp_path: Path) -> None:
    path = tmp_path / "health.csv"
    log = HealthLog(path, lambda: {"temp_c": 71.5, "camera": "ok"}, wall=lambda: 1000.0)
    log.write()
    log.write()
    lines = path.read_text().splitlines()
    assert lines[0] == ",".join(("t", *FIELDS))
    assert lines[1:] == ["1000,,71.5,,,,,,ok"] * 2
    with patch("rtdms_pi.health_log.MAX_BYTES", 10):
        log.write()
    assert (tmp_path / "health.old.csv").exists() and len(path.read_text().splitlines()) == 2
