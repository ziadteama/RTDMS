"""Dash cam: the last seconds of the sim window, kept in memory, written as a clip on a crash.

Frames are JPEGs (pygame encodes them) in a ring of `pre_s + post_s` seconds. A crash (or the
V key) marks a moment; `post_s` later the clip from `pre_s` before it to `post_s` after it is
written as an MJPEG AVI - stdlib only, plays in Windows Media Player and VLC.
"""

from __future__ import annotations

import io
import queue
import struct
import threading
import time
from collections import deque
from collections.abc import Callable
from datetime import datetime
from pathlib import Path

import pygame


def _chunk(fourcc: bytes, data: bytes) -> bytes:
    return fourcc + struct.pack("<I", len(data)) + data + (b"\0" if len(data) % 2 else b"")


def _list(kind: bytes, data: bytes) -> bytes:
    return b"LIST" + struct.pack("<I", len(data) + 4) + kind + data


def write_avi(path: Path, frames: list[bytes], fps: float, size: tuple[int, int]) -> None:
    """MJPEG frames into an AVI file (one video stream, every frame a key frame)."""
    w, h = size
    n, big = len(frames), max(len(f) for f in frames)
    avih = struct.pack(
        "<14I", round(1e6 / fps), int(big * fps), 0, 0x10, n, 0, 1, big, w, h, 0, 0, 0, 0
    )
    strh = struct.pack(
        "<4s4sIHHIIIIIIiI4h",
        b"vids",
        b"MJPG",
        0,
        0,
        0,
        0,
        1000,
        round(fps * 1000),
        0,
        n,
        big,
        -1,
        0,
        0,
        0,
        w,
        h,
    )
    strf = struct.pack("<IiiHH4sIiiII", 40, w, h, 1, 24, b"MJPG", w * h * 3, 0, 0, 0, 0)
    hdrl = _list(
        b"hdrl",
        _chunk(b"avih", avih) + _list(b"strl", _chunk(b"strh", strh) + _chunk(b"strf", strf)),
    )
    movi, index, offset = [], [], 4  # idx1 offsets count from the 'movi' tag
    for f in frames:
        c = _chunk(b"00dc", f)
        movi.append(c)
        index.append(struct.pack("<4sIII", b"00dc", 0x10, offset, len(f)))
        offset += len(c)
    body = b"AVI " + hdrl + _list(b"movi", b"".join(movi)) + _chunk(b"idx1", b"".join(index))
    tmp = path.with_suffix(".part")
    tmp.write_bytes(b"RIFF" + struct.pack("<I", len(body)) + body)
    tmp.replace(path)  # a half-written clip never carries the .avi name


class DashCam:
    def __init__(
        self,
        folder: Path,
        pre_s: float = 15.0,
        post_s: float = 5.0,
        fps: float = 15.0,
        width: int = 960,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.folder, self.pre_s, self.post_s, self.fps, self.width = (
            folder,
            pre_s,
            post_s,
            fps,
            width,
        )
        self.clock = clock
        self.frames: deque[tuple[float, bytes]] = deque()
        self.size: tuple[int, int] | None = None
        self.last = -1e9
        self.pending: tuple[float, str] | None = None  # (moment, label) waiting for post_s
        self.message: tuple[float, str] | None = None  # (when, text) for the on-screen toast
        self.lock = threading.Lock()
        self.saver: threading.Thread | None = None
        self.font: pygame.font.Font | None = None
        self.todo: queue.Queue[tuple[float, pygame.Surface] | None] = queue.Queue(maxsize=4)
        self.worker = threading.Thread(target=self._encode, name="dashcam", daemon=True)
        self.worker.start()

    def capture(self, screen: pygame.Surface) -> None:
        """Call once a frame after drawing; keeps `fps` frames a second, scaled to `width`."""
        now = self.clock()
        if now - self.last < 0.9 / self.fps:  # slack: a 30 Hz loop must not drop to 10 fps
            return
        self.last = now
        sw, sh = screen.get_size()
        self.size = (self.width, round(sh * self.width / sw) // 2 * 2)
        try:  # a busy encoder drops a frame rather than slowing the driving loop
            self.todo.put_nowait((now, pygame.transform.smoothscale(screen, self.size)))
        except queue.Full:
            pass

    def _encode(self) -> None:
        while (item := self.todo.get()) is not None:
            t, surf = item
            buf = io.BytesIO()
            pygame.image.save(surf, buf, "frame.jpg")
            with self.lock:
                self.frames.append((t, buf.getvalue()))
                while self.frames and self.frames[0][0] < t - self.pre_s - self.post_s - 1.0:
                    self.frames.popleft()

    def trigger(self, label: str) -> None:
        """Mark this moment (a crash); a second trigger before the clip is written is ignored."""
        if self.pending is None:
            self.pending = (self.clock(), label)

    def poll(self, force: bool = False) -> None:
        """Call once a frame: writes the clip once `post_s` has passed since the trigger."""
        if self.pending is None or (not force and self.clock() < self.pending[0] + self.post_s):
            return
        t, label = self.pending
        self.pending = None
        with self.lock:
            clip = [(ft, f) for ft, f in self.frames if t - self.pre_s <= ft <= t + self.post_s]
        if len(clip) < 2 or self.size is None:
            return
        name = f"{label}_{datetime.now():%Y%m%d-%H%M%S}.avi"
        self.saver = threading.Thread(target=self._save, args=(name, clip, self.size))
        self.saver.start()

    def _save(self, name: str, clip: list[tuple[float, bytes]], size: tuple[int, int]) -> None:
        fps = (len(clip) - 1) / max(clip[-1][0] - clip[0][0], 1e-3)  # real rate, not nominal
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            path = self.folder / name
            write_avi(path, [f for _, f in clip], fps, size)
            text = f"Dash cam saved {clip[-1][0] - clip[0][0]:.0f} s: {path}"
        except OSError as e:
            text = f"Dash cam could not save: {e}"
        print(text)
        self.message = (self.clock(), text)

    def draw(self, screen: pygame.Surface) -> None:
        """REC badge above the status panel; a toast at the bottom for 6 s after a save."""
        if self.font is None:
            self.font = pygame.font.SysFont("segoeui", 15, bold=True)
        now, w, h = self.clock(), *screen.get_size()
        if self.pending is not None:
            left = self.pending[0] + self.post_s - now
            text, color = f"DASH CAM  saving crash clip in {max(left, 0):.0f} s", (255, 90, 80)
        else:
            text, color = f"DASH CAM  last {self.pre_s:.0f} s", (235, 235, 235)
        label = self.font.render(text, True, color)
        box = pygame.Rect(w - 370, 64, label.get_width() + 34, 28)
        pygame.draw.rect(screen, (20, 22, 28), box, border_radius=14)
        on = int(now * 2) % 2 == 0  # the dot blinks once a second
        pygame.draw.circle(
            screen, (230, 40, 40) if on else (90, 30, 30), (box.x + 14, box.centery), 6
        )
        screen.blit(label, (box.x + 26, box.y + 4))
        if self.message is not None and now - self.message[0] < 6.0:
            toast = self.font.render(self.message[1], True, (255, 255, 255))
            r = toast.get_rect(midbottom=(w // 2, h - 24)).inflate(28, 14)
            pygame.draw.rect(screen, (30, 110, 60), r, border_radius=10)
            screen.blit(toast, toast.get_rect(center=r.center))

    def close(self) -> None:
        """Writes a clip still waiting for its after-crash seconds, then stops."""
        self.poll(force=True)
        if self.saver is not None:
            self.saver.join()
        try:
            self.todo.put(None, timeout=1.0)
        except queue.Full:
            pass
