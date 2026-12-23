"""Driver-cam panel: MJPEG parsing, the newest-frame reader, and the fake Pi's stream/calibrate."""

import io
import json
import socket
import time
from urllib.request import Request, urlopen

import pygame
import pytest

from rtdms_sim.camera_view import DriverCam, MjpegReader, post_calibrate, read_part
from rtdms_sim.fake_pi import FakePi, serve
from rtdms_sim.webcam_pi import FrameShare


def part(jpeg: bytes) -> bytes:
    return (b"--frame\r\nContent-Type: image/jpeg\r\nContent-Length: "
            + str(len(jpeg)).encode() + b"\r\n\r\n" + jpeg + b"\r\n")


def test_read_part_reads_frames_in_order_and_stops_at_the_end() -> None:
    s = io.BytesIO(part(b"\xff\xd8one\xff\xd9") + part(b"\xff\xd8two\xff\xd9"))
    assert read_part(s) == b"\xff\xd8one\xff\xd9"
    assert read_part(s) == b"\xff\xd8two\xff\xd9"
    with pytest.raises(EOFError):
        read_part(s)


def test_reader_keeps_the_newest_frame() -> None:
    class Opener:
        def __call__(self, url: str, timeout: float) -> io.BytesIO:
            return io.BytesIO(part(b"a") + part(b"bb"))

    r = MjpegReader("x", opener=Opener())
    r.start()
    deadline = time.monotonic() + 2
    while r.latest()[1] != b"bb" and time.monotonic() < deadline:
        time.sleep(0.01)
    r.stop()
    seq, jpeg, age, _ = r.latest()
    assert jpeg == b"bb" and seq >= 2 and age < 2


def free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return int(s.getsockname()[1])


def test_fake_pi_serves_the_stream_and_calibrate() -> None:
    share = FrameShare()
    with share._lock:  # a frame without needing OpenCV
        share._jpeg, share._seq = b"\xff\xd8x\xff\xd9", 1
    rt, cam = free_port(), free_port()
    servers = serve(FakePi(), "127.0.0.1", rt, cam, frames=share.latest,
                    on_calibrate=share.request_calibration)
    try:
        with urlopen(f"http://127.0.0.1:{cam}/stream.mjpg", timeout=3) as r:
            assert read_part(r) == b"\xff\xd8x\xff\xd9"
        assert post_calibrate(f"http://127.0.0.1:{cam}/calibrate")
        assert share.take_calibration() and not share.take_calibration()
        with urlopen(f"http://127.0.0.1:{cam}/status", timeout=3) as r:
            assert "drowsiness" in json.load(r)
        req = Request(f"http://127.0.0.1:{rt}/driver", json.dumps({"phone_call": True}).encode())
        with urlopen(req, timeout=3) as r:
            assert json.load(r) == {"ok": True}
    finally:
        for s in servers:
            s.shutdown()


def test_lane_assist_button_is_drawn_and_clickable() -> None:
    pygame.init()
    clicks: list[str] = []
    cam = DriverCam(None, None, lambda: clicks.append("reset"), lambda: clicks.append("lane"))
    surf = pygame.Surface((1920, 1080))
    cam.draw(surf, None, {})
    off = surf.copy()
    cam.lane_on = True
    cam.draw(surf, None, {})
    r = cam.lane.rect
    assert pygame.image.tobytes(surf.subsurface(r), "RGB") != pygame.image.tobytes(
        off.subsurface(r), "RGB")
    assert cam.click(r.center) and clicks == ["lane"]
