import struct
import time
from pathlib import Path

import pygame

from rtdms_sim.dashcam import DashCam, write_avi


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
    cam = DashCam(tmp_path, pre_s=2.0, post_s=1.0, fps=10.0, width=64, clock=lambda: now[0])
    screen = pygame.Surface((320, 180))

    def run_until(t: float) -> None:
        while now[0] < t:
            now[0] = round(now[0] + 0.1, 3)
            screen.fill((int(now[0] * 20) % 255, 0, 0))
            cam.capture(screen)
            while not cam.todo.empty():  # let the encoder keep up
                time.sleep(0.001)
            cam.poll()

    run_until(5.0)
    cam.trigger("crash")
    cam.trigger("crash")  # the same crash's second impulse adds nothing
    run_until(5.9)
    assert cam.pending is not None  # still recording the after-crash second
    run_until(6.2)
    assert cam.pending is None
    cam.close()
    (clip,) = tmp_path.glob("crash_*.avi")
    frames = avi_frames(clip.read_bytes())
    assert 29 <= len(frames) <= 31  # 2 s before + 1 s after at 10 fps
    assert all(f[:2] == b"\xff\xd8" for f in frames)  # JPEGs


def test_quitting_right_after_a_crash_still_writes_the_clip(tmp_path: Path) -> None:
    now = [0.0]
    cam = DashCam(tmp_path, pre_s=2.0, post_s=5.0, fps=10.0, width=64, clock=lambda: now[0])
    screen = pygame.Surface((320, 180))
    for _ in range(20):
        now[0] += 0.1
        cam.capture(screen)
        while not cam.todo.empty():
            time.sleep(0.001)
    time.sleep(0.05)
    cam.trigger("crash")
    cam.close()
    assert len(list(tmp_path.glob("crash_*.avi"))) == 1
