import io
import struct
from datetime import datetime
from pathlib import Path

import pygame

from rtdms_sim.dashcam import DashCam, jpeg_size, stamp, write_avi


def _jpeg() -> bytes:
    buf = io.BytesIO()
    pygame.image.save(pygame.Surface((64, 48)), buf, "f.jpg")
    return buf.getvalue()


JPEG = _jpeg()


def avi_frames(data: bytes) -> list[bytes]:
    assert data[:4] == b"RIFF" and data[8:12] == b"AVI "
    assert struct.unpack("<I", data[4:8])[0] == len(data) - 8
    movi = data.index(b"movi") + 4
    out, i = [], movi
    while data[i : i + 4] == b"00dc":
        n = struct.unpack("<I", data[i + 4 : i + 8])[0]
        out.append(data[i + 8 : i + 8 + n])
        i += 8 + n + n % 2
    assert data[i : i + 4] == b"idx1"
    assert struct.unpack("<I", data[i + 4 : i + 8])[0] == 16 * len(out)
    return out


def test_write_avi_holds_every_frame_and_an_index(tmp_path: Path) -> None:
    frames = [b"\xff\xd8abc\xff\xd9", b"\xff\xd8de\xff\xd9"]  # odd and even lengths
    write_avi(tmp_path / "c.avi", frames, 15.0, (64, 36))
    assert avi_frames((tmp_path / "c.avi").read_bytes()) == frames
    assert not (tmp_path / "c.part").exists()


def test_a_crash_saves_the_seconds_around_it(tmp_path: Path) -> None:
    now = [0.0]
    cam = DashCam(tmp_path, pre_s=2.0, post_s=1.0, fps=10.0, clock=lambda: now[0])

    def run_until(t: float) -> None:
        while now[0] < t:
            now[0] = round(now[0] + 0.1, 3)
            for name in ("front", "rear"):
                cam.keep_jpeg(name, JPEG)
            cam.poll()

    run_until(5.0)
    assert cam.trigger("crash") is not None
    assert cam.trigger("crash") is None  # the same crash's second impulse adds nothing
    run_until(5.9)
    assert cam.pending is not None  # still recording the after-crash second
    run_until(6.2)
    assert cam.pending is None
    cam.close()
    front, rear = sorted(tmp_path.glob("crash_*.avi"))
    assert front.name.endswith("_front.avi") and rear.name.endswith("_rear.avi")
    assert front.name[: -len("_front.avi")] == rear.name[: -len("_rear.avi")]  # one crash
    for clip in (front, rear):
        frames = avi_frames(clip.read_bytes())
        assert 29 <= len(frames) <= 31  # 2 s before + 1 s after at 10 fps
        assert all(f[:2] == b"\xff\xd8" for f in frames)  # JPEGs


def test_quitting_right_after_a_crash_still_writes_the_clip(tmp_path: Path) -> None:
    now = [0.0]
    cam = DashCam(tmp_path, pre_s=2.0, post_s=5.0, fps=10.0, clock=lambda: now[0])
    for _ in range(20):
        now[0] += 0.1
        cam.keep_jpeg("front", JPEG)
    cam.trigger("crash")
    cam.close()
    assert len(list(tmp_path.glob("crash_*.avi"))) == 1


def test_the_stamp_is_burned_into_the_frame() -> None:
    pygame.font.init()
    frame = pygame.Surface((640, 360))
    stamp(frame, "rear", datetime(2026, 12, 2, 19, 21, 27), ("52 km/h", "N0.00100 E0.00200"))

    assert pygame.transform.average_color(frame, pygame.Rect(0, 330, 640, 30))[:3] != (0, 0, 0)
    assert pygame.transform.average_color(frame, pygame.Rect(0, 0, 200, 20))[:3] != (0, 0, 0)


def test_driver_camera_jpegs_are_kept_as_they_are(tmp_path: Path) -> None:
    now = [0.0]
    cam = DashCam(tmp_path, pre_s=2.0, post_s=1.0, fps=10.0, clock=lambda: now[0])
    jpeg = JPEG
    assert jpeg_size(jpeg) == (64, 48)
    for _ in range(40):  # 30 fps stream, kept at 10 fps
        now[0] = round(now[0] + 1 / 30, 4)
        cam.keep_jpeg("driver", jpeg)
    cam.trigger("crash")
    for _ in range(40):
        now[0] = round(now[0] + 1 / 30, 4)
        cam.keep_jpeg("driver", jpeg)
        cam.poll()
    cam.close()
    (clip,) = tmp_path.glob("crash_*_driver.avi")
    frames = avi_frames(clip.read_bytes())
    assert 20 <= len(frames) <= 27 and all(f == jpeg for f in frames)  # untouched bytes
