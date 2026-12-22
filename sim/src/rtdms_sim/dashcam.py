"""Dash cam: live cameras (the driver camera), the last seconds kept in memory, saved on a crash.

Each camera (channel) feeds JPEGs, kept as they come in a ring of `pre_s + post_s` seconds.
A crash (or the V key) marks a moment; `post_s` later each camera's clip from `pre_s` before it
to `post_s` after it is written as an MJPEG AVI (`crash_<date>-<time>_driver.avi`; stdlib only,
plays in Windows Media Player and VLC). The road clips (front, rear) are rendered after the
drive from CARLA's recorder log: see replay_clips.py.
"""

from __future__ import annotations

import functools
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


def jpeg_size(data: bytes) -> tuple[int, int] | None:
    """(width, height) from a JPEG's frame header, without decoding it."""
    i = 2
    while i + 9 <= len(data):
        if data[i] != 0xFF:
            return None
        marker, length = data[i + 1], struct.unpack(">H", data[i + 2 : i + 4])[0]
        if marker in (0xC0, 0xC1, 0xC2):  # start of frame: precision, height, width
            h, w = struct.unpack(">HH", data[i + 5 : i + 9])
            return w, h
        i += 2 + length
    return None


@functools.cache
def _stamp_font(size: int) -> pygame.font.Font:
    return pygame.font.SysFont("consolas", size, bold=True)


def stamp(surf: pygame.Surface, channel: str, when: datetime, lines: tuple[str, ...]) -> None:
    """Burns the dash-cam overlay into the frame: camera name top left, time/speed/GPS bottom."""
    w, h = surf.get_size()
    font = _stamp_font(max(12, h // 32))
    pad = max(4, h // 90)
    top = font.render(f"RTDMS  {channel.upper()}", True, (255, 255, 255))
    surf.blit(top, (pad * 2, pad))
    text = "   ".join((f"{when:%Y/%m/%d %H:%M:%S}", *lines))
    bottom = font.render(text, True, (255, 255, 255))
    bar = pygame.Surface((w, bottom.get_height() + pad * 2), pygame.SRCALPHA)
    bar.fill((0, 0, 0, 140))
    surf.blit(bar, (0, h - bar.get_height()))
    surf.blit(bottom, (pad * 2, h - bottom.get_height() - pad))


def gps_text(lat: float, lon: float) -> str:
    return f"{'N' if lat >= 0 else 'S'}{abs(lat):.5f} {'E' if lon >= 0 else 'W'}{abs(lon):.5f}"


class DashCam:
    def __init__(
        self,
        folder: Path,
        pre_s: float = 15.0,
        post_s: float = 5.0,
        fps: float = 15.0,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.folder, self.pre_s, self.post_s, self.fps = folder, pre_s, post_s, fps
        self.clock = clock
        self.frames: dict[str, deque[tuple[float, bytes]]] = {}
        self.sizes: dict[str, tuple[int, int]] = {}
        self.last: dict[str, float] = {}
        self.pending: tuple[float, str, datetime] | None = None  # (moment, label, wall time)
        self.message: tuple[float, str] | None = None  # (when, text) for the on-screen toast
        self.lock = threading.Lock()
        self.saver: threading.Thread | None = None
        self.font: pygame.font.Font | None = None
        pygame.font.init()

    def keep_jpeg(self, channel: str, jpeg: bytes) -> None:
        """A frame that is already a JPEG (the driver camera's stream): kept as it is, no
        decoding or encoding, so it costs next to nothing. Any thread; `fps` a second."""
        now = self.clock()
        if now - self.last.get(channel, -1e9) < 0.9 / self.fps:
            return
        size = jpeg_size(jpeg)
        if size is None:
            return
        self.last[channel] = now
        with self.lock:
            if self.sizes.setdefault(channel, size) != size:  # the stream changed size: restart
                self.sizes[channel] = size
                self.frames[channel] = deque()
            ring = self.frames.setdefault(channel, deque())
            ring.append((now, jpeg))
            while ring and ring[0][0] < now - self.pre_s - self.post_s - 1.0:
                ring.popleft()

    def trigger(self, label: str) -> datetime | None:
        """Mark this moment (a crash) and return its time, which names the clips; a second
        trigger before the clip is written is ignored (None)."""
        if self.pending is not None:
            return None
        self.pending = (self.clock(), label, datetime.now())
        return self.pending[2]

    def poll(self, force: bool = False) -> None:
        """Call once a frame: writes the clips once `post_s` has passed since the trigger."""
        if self.pending is None or (not force and self.clock() < self.pending[0] + self.post_s):
            return
        t, label, when = self.pending
        self.pending = None
        with self.lock:
            clips = {
                ch: (
                    self.sizes[ch],
                    [(ft, f) for ft, f in ring if t - self.pre_s <= ft <= t + self.post_s],
                )
                for ch, ring in self.frames.items()
            }
        clips = {ch: c for ch, c in clips.items() if len(c[1]) >= 2}
        if clips:
            name = f"{label}_{when:%Y%m%d-%H%M%S}"
            self.saver = threading.Thread(target=self._save, args=(name, clips))
            self.saver.start()

    def _save(
        self, name: str, clips: dict[str, tuple[tuple[int, int], list[tuple[float, bytes]]]]
    ) -> None:
        try:
            self.folder.mkdir(parents=True, exist_ok=True)
            for ch, (size, clip) in clips.items():
                fps = (len(clip) - 1) / max(clip[-1][0] - clip[0][0], 1e-3)  # real rate
                write_avi(self.folder / f"{name}_{ch}.avi", [f for _, f in clip], fps, size)
            secs = max(c[-1][0] - c[0][0] for _, c in clips.values())
            text = f"Dash cam saved {secs:.0f} s ({' + '.join(clips)}): {self.folder / name}_*.avi"
        except OSError as e:
            text = f"Dash cam could not save: {e}"
        print(text)
        self.message = (self.clock(), text)

    def draw(self, screen: pygame.Surface) -> None:
        """REC badge above the status panel; a toast at the bottom for 6 s after a save."""
        if self.font is None:
            self.font = pygame.font.SysFont("segoeui", 15, bold=True)
        now, w, h = self.clock(), *screen.get_size()
        with self.lock:
            cams = " + ".join(self.frames) or "starting"
        if self.pending is not None:
            left = self.pending[0] + self.post_s - now
            text, color = f"DASH CAM  saving crash clip in {max(left, 0):.0f} s", (255, 90, 80)
        else:
            text, color = f"DASH CAM {cams} + road  last {self.pre_s:.0f} s", (235, 235, 235)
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
