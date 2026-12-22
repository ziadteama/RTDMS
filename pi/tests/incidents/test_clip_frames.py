"""FR-CLP-1: synthetic JPEGs through the real source, ring, sink, store, ffmpeg and HTTP path."""

from __future__ import annotations

import io
import json
import shutil
import subprocess
import sys
import threading
import time
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from rtdms_pi.config import RuntimeConfig
from rtdms_pi.incidents.clip import Mp4Transcoder
from rtdms_pi.incidents.frames import ClipRecorder
from rtdms_pi.incidents.http_routes import handle
from rtdms_pi.incidents.ring import Entry, FrameRing
from rtdms_pi.incidents.sink import RingIncidentSink
from rtdms_pi.incidents.store import IncidentStore, constant_rate
from rtdms_pi.sources import StreamPipelineSource

HAS_FFMPEG = bool(shutil.which("ffmpeg") and shutil.which("ffprobe"))
needs_ffmpeg = pytest.mark.skipif(not HAS_FFMPEG, reason="ffmpeg/ffprobe not installed")
OWNER = SimpleNamespace(bearer=lambda header: True)


def wait(condition: Any, timeout: float = 5.0) -> None:
    end = time.monotonic() + timeout
    while not condition():
        assert time.monotonic() < end, "timed out"
        time.sleep(0.002)


def jpeg(mode: str, shade: int) -> bytes:
    image = pytest.importorskip("PIL.Image")
    out = io.BytesIO()
    image.new(mode, (64, 48), shade if mode == "L" else (shade, shade, shade)).save(out, "JPEG")
    return out.getvalue()


def frame(t: float, data: bytes = b"\xff\xd8\xff\xd9") -> Entry:
    return Entry(t_mono=t, t_wall=0.0, jpeg=data, status={}, alert={})


def get(store: IncidentStore, sink: Any, inc_id: str, name: str) -> tuple[int, bytes]:
    code, _, body = handle(
        "GET", f"/incidents/{inc_id}/{name}", {"Authorization": "x"}, b"", store, sink,
        OWNER,  # type: ignore[arg-type]
    )
    return code, body if isinstance(body, bytes) else b"".join(body)  # type: ignore[arg-type]


def test_dropped_frames_keep_real_speed() -> None:
    shots = [frame(10.0, b"a"), frame(10.1, b"b"), frame(10.5, b"c"), frame(10.6, b"d")]
    assert constant_rate(shots, 10.0) == [b"a", b"b", b"b", b"b", b"b", b"c", b"d"]
    assert constant_rate([], 10.0) == []


def test_recorder_bounds_rate_and_reuses_jpeg() -> None:
    encoded: list[object] = []
    recorder = ClipRecorder(fps=10.0, encode=lambda view: encoded.append(view) or b"x")
    for i in range(30):  # 30 fps camera, a viewer's JPEG for every frame
        recorder.offer_jpeg(b"v", 100.0 + i / 30)
    recorder.offer_jpeg(b"v", 100.0 + 29 / 30)  # the same capture again: a stalled camera
    assert len(recorder.ring) == 10
    assert encoded == []
    recorder.close()


def test_encoder_never_blocks_the_caller_and_clear_drops_in_flight() -> None:
    started, release = threading.Event(), threading.Event()

    def slow(view: object) -> bytes:
        started.set()
        assert release.wait(5)
        return b"old"

    recorder = ClipRecorder(encode=slow)
    recorder.offer_view("v", 1.0)
    assert started.wait(5)
    recorder.offer_view("waiting", 2.0)  # returns while the encoder is stuck
    recorder.clear()
    release.set()
    recorder.close()
    assert len(recorder.ring) == 0


def test_encoder_failure_is_contained() -> None:
    calls: list[object] = []

    def bad(view: object) -> bytes:
        calls.append(view)
        if view == "bad":
            raise RuntimeError("no encoder")
        return b"ok"

    recorder = ClipRecorder(encode=bad)
    recorder.offer_view("bad", 1.0)
    wait(lambda: calls == ["bad"])
    recorder.offer_view("good", 2.0)
    wait(lambda: len(recorder.ring) == 1)
    recorder.close()


def test_reset_leaves_no_frames(tmp_path: Path) -> None:
    recorder = ClipRecorder()
    scheduled: list[Any] = []
    sink = RingIncidentSink(
        FrameRing(), IncidentStore(tmp_path), frames=recorder, clock=lambda: 30.0,
        scheduler=lambda delay, call: scheduled.append(call),
    )
    recorder.offer_jpeg(b"a", 29.0)
    sink.report({"t_crash": 29000, "g_peak": 4.0}, clock_offset=0)
    sink.retire(True)
    scheduled[0]()
    assert len(recorder.ring) == 0
    assert list(tmp_path.iterdir()) == []


def saved(tmp_path: Path, frames: list[Entry], inc: str = "2026-01-01T00-00-00-000Z") -> Path:
    meta = {"id": inc, "t_crash": 1, "g_peak": 1.0}
    return IncidentStore(tmp_path).save_incident(inc, meta, [], frames=frames)


def test_no_frames_is_unavailable_not_pending(tmp_path: Path) -> None:
    directory = saved(tmp_path, [])
    meta = json.loads((directory / "meta.json").read_text())
    assert meta["mp4_error"] == "no frames" and "duration_s" not in meta
    assert not list(directory.glob("clip*"))
    code, body = get(IncidentStore(tmp_path), None, directory.name, "clip.mp4")
    assert code == 404 and b"clip unavailable" in body


@pytest.mark.parametrize("ffmpeg", ["rtdms-no-such-ffmpeg", "false"])
def test_missing_or_failing_ffmpeg(tmp_path: Path, ffmpeg: str) -> None:
    directory = saved(tmp_path, [frame(0.0)])
    pending = get(IncidentStore(tmp_path), None, directory.name, "clip.mp4")
    assert b"not found" in pending[1]
    assert Mp4Transcoder(ffmpeg_bin=ffmpeg).transcode(directory) is False
    meta = json.loads((directory / "meta.json").read_text())
    assert meta["clip_ready"] is False
    assert (meta["mp4_error"] == "ffmpeg missing") is (ffmpeg != "false")
    assert not (directory / "clip.mp4").exists() and not (directory / "clip.mp4.tmp").exists()
    code, body = get(IncidentStore(tmp_path), None, directory.name, "clip.mp4")
    assert code == 404 and b"clip unavailable" in body


def test_recover_requeues_only_pending(tmp_path: Path) -> None:
    pending = saved(tmp_path, [frame(0.0)])
    failed = saved(tmp_path, [frame(0.0)], "2026-01-01T00-00-01-000Z")
    Mp4Transcoder(ffmpeg_bin="false").transcode(failed)
    queued: list[Path] = []
    transcoder = Mp4Transcoder()
    transcoder.enqueue = queued.append  # type: ignore[method-assign]
    transcoder.recover(tmp_path)
    assert queued == [pending]


class Pipe:
    def process(self, view: Any, t: float) -> Any:
        return SimpleNamespace(view=view)


@needs_ffmpeg
def test_end_to_end_mp4(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    """25 fps camera for 3 s with a 1 s hole; a viewer connects for the last part."""
    gray, colour = jpeg("L", 60), jpeg("RGB", 180)
    times = [100.0 + i * 0.04 for i in range(75) if not 25 <= i < 50]
    recorder = ClipRecorder(fps=10.0, encode=lambda view: view)
    offered: list[float] = []
    offer_view = recorder.offer_view

    def paced(view: Any, t: float) -> None:  # wait for the encoder thread: deterministic
        before = len(recorder.ring)
        offer_view(view, t)
        offered.append(t)
        if recorder._last == t:
            wait(lambda: len(recorder.ring) > before)

    recorder.offer_view = paced  # type: ignore[method-assign]
    done = threading.Event()

    class Shared:
        def __init__(self) -> None:
            self.cond = threading.Condition()
            self.running = True
            self.status: dict[str, Any] = {}
            self.jpeg: bytes | None = None
            self.viewers = 0

    def pipeline(args: object, shared: Any) -> None:
        pipe = module.DistractionPipeline()
        for t in times:
            shared.viewers = int(t >= 102.5)
            pipe.process(gray, t)
            if shared.viewers:
                shared.jpeg = colour
        done.set()

    module = SimpleNamespace(
        Shared=Shared, DistractionPipeline=Pipe, pipeline_loop=pipeline, parse_args=lambda a: a
    )
    monkeypatch.setitem(sys.modules, "stream", module)
    source = StreamPipelineSource(RuntimeConfig())
    source.clip = recorder
    source.start(lambda result: None)
    assert done.wait(10)
    source.stop()
    assert offered and max(offered) < 102.5  # with a viewer the stream's JPEG is reused
    assert any(e.jpeg == colour for e in recorder.ring.window(102.5, 103.0))

    store = IncidentStore(tmp_path)
    transcoder = Mp4Transcoder()
    scheduled: list[Any] = []
    sink = RingIncidentSink(
        FrameRing(), store, transcoder, frames=recorder, clock=lambda: 103.0,
        scheduler=lambda delay, call: scheduled.append(call),
    )
    inc_id = sink.report({"t_crash": 102000, "g_peak": 4.0}, clock_offset=0)
    scheduled[0]()
    transcoder.stop(timeout=60)
    recorder.close()

    item = store.list_items()[0]
    assert item["clip_ready"] is True and item["size_bytes"] > 0
    assert not (tmp_path / inc_id / "clip.avi").exists()
    code, body = get(store, sink, inc_id, "clip.mp4")
    assert code == 200
    assert body.index(b"moov") < body.index(b"mdat")  # faststart
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-count_frames", "-select_streams", "v:0", "-show_entries",
         "stream=codec_name,pix_fmt,width,height,nb_read_frames:format=duration", "-of", "json",
         str(tmp_path / inc_id / "clip.mp4")],
        check=True, capture_output=True,
    )
    info = json.loads(probe.stdout)
    stream = info["streams"][0]
    assert (stream["codec_name"], stream["pix_fmt"]) == ("h264", "yuv420p")
    assert (stream["width"], stream["height"]) == (64, 48)
    span = max(e.t_mono for e in recorder.ring.window(0, 200)) - 100.0
    assert int(stream["nb_read_frames"]) == item["duration_s"] * 10 == round(span * 10) + 1
    assert float(info["format"]["duration"]) == pytest.approx(item["duration_s"], abs=0.05)
    assert item["duration_s"] == pytest.approx(3.0, abs=0.15)  # the hole is kept, not skipped
