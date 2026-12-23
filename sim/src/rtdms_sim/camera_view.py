"""Driver cam: the DMS camera's live stream inside the sim window, with Calibrate and Reset buttons.

The camera server (the Pi's runtime, or the webcam Pi) serves `/stream.mjpg` (multipart JPEG) and
`POST /calibrate`. A background thread keeps only the newest JPEG; the window decodes it once per
new frame. Nothing here decides anything: the panel shows what the camera and fusion already say.
"""

from __future__ import annotations

import io
import math
import threading
import time
from collections.abc import Callable
from typing import IO, Any
from urllib.request import Request, urlopen

import pygame

from .bridge import PiState
from .hud import AMBER, GREEN, MUTED, RAISED, RED, SOFT, TEXT, UNLIT, card, dot, font

ALERT = {  # fusion's pattern -> (words for the driver, colour)
    "none": ("None", GREEN),
    "short_beep": ("Short beep", (230, 200, 40)),
    "repeated": ("Fast beeps", (240, 140, 30)),
    "continuous": ("Steady tone", (235, 90, 30)),
    "max": ("Full alarm", RED),
}
CALIBRATION_TEXT = {  # the camera server's calibration_step -> what the driver should do
    "waiting_face": ("Look at the camera", "waiting for your face"),
    "countdown_open": ("Get ready", "eyes OPEN, look ahead, in"),
    "open": ("Eyes OPEN, look ahead", "keep still for"),
    "countdown_closed": ("Get ready", "CLOSE your eyes in"),
    "closed": ("Eyes CLOSED", "keep them shut for"),
}
CLOSURE_LIMIT_MS = 8000.0  # eyes shut this long = not responding (fusion's emergency monitor)


def read_part(stream: IO[bytes]) -> bytes:
    """One JPEG from a multipart/x-mixed-replace stream (parts carry Content-Length)."""
    length = None
    while True:
        line = stream.readline()
        if not line:
            raise EOFError("stream closed")
        line = line.strip()
        if line.lower().startswith(b"content-length:"):
            length = int(line.split(b":", 1)[1])
        elif not line and length is not None:
            break
    data = stream.read(length)
    if len(data) != length:
        raise EOFError("short frame")
    return data


class MjpegReader:
    """Keeps the newest frame of an MJPEG stream; reconnects forever; never blocks the caller."""

    def __init__(self, url: str, opener: Callable[..., Any] = urlopen) -> None:
        self.url, self.opener = url, opener
        self._lock = threading.Lock()
        self._jpeg: bytes | None = None
        self._seq, self._t = 0, 0.0
        self._times: list[float] = []
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None
        self.on_frame: Callable[[bytes], None] | None = None  # every JPEG, on the reader thread

    def start(self) -> None:
        self._thread = threading.Thread(target=self._loop, daemon=True, name="driver-cam")
        self._thread.start()

    def stop(self) -> None:
        self._stop.set()

    def latest(self) -> tuple[int, bytes | None, float, float]:
        """(sequence number, jpeg, age in s, stream fps)."""
        now = time.monotonic()
        with self._lock:
            ts = [t for t in self._times if now - t <= 2.0]
            fps = (len(ts) - 1) / (ts[-1] - ts[0]) if len(ts) > 1 and ts[-1] > ts[0] else 0.0
            age = now - self._t if self._jpeg is not None else math.inf
            return self._seq, self._jpeg, age, fps

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                with self.opener(self.url, timeout=5) as r:
                    while not self._stop.is_set():
                        self._push(read_part(r))
            except (OSError, EOFError, ValueError):
                self._stop.wait(1.0)

    def _push(self, jpeg: bytes) -> None:
        now = time.monotonic()
        with self._lock:
            self._jpeg, self._seq, self._t = jpeg, self._seq + 1, now
            self._times = [t for t in self._times if now - t <= 2.0] + [now]
        if self.on_frame is not None:
            self.on_frame(jpeg)


def post_calibrate(url: str) -> bool:
    """Start the camera server's own calibration (empty POST /calibrate)."""
    try:
        with urlopen(Request(url, data=b"", method="POST"), timeout=3) as r:
            return bool(200 <= r.status < 300)
    except OSError:
        return False


class Button:
    def __init__(self, label: str, key: str) -> None:
        self.label, self.key = label, key
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.flash_until = 0.0

    def hit(self, pos: tuple[int, int]) -> bool:
        if self.rect.collidepoint(pos):
            self.flash_until = time.monotonic() + 0.25
            return True
        return False


class DriverCam:
    """The right-hand panel: live view, what the monitor sees, eye-closure meter, calibration
    coach, buttons. `on_reset` / `on_lane` run when their button is clicked (keys: app.py)."""

    def __init__(
        self,
        stream_url: str | None,
        calibrate_url: str | None,
        on_reset: Callable[[], None],
        on_lane: Callable[[], None] | None = None,
        reader: MjpegReader | None = None,
    ) -> None:
        self.reader = reader or (MjpegReader(stream_url) if stream_url else None)
        self.calibrate_url, self.on_reset = calibrate_url, on_reset
        self.k = 0.0  # scale of the fonts below (set by the first draw)
        self.calibrate, self.reset = Button("Calibrate", "K"), Button("Reset car", "R")
        self.lane, self.on_lane, self.lane_on = Button("Lane assist", "E"), on_lane, False
        self._img: pygame.Surface | None = None
        self._seq = -1
        self._note, self._note_until = "", 0.0
        if self.reader is not None:
            self.reader.start()

    # actions --------------------------------------------------------------------------------
    def start_calibration(self) -> None:
        self.calibrate.flash_until = time.monotonic() + 0.25
        if self.calibrate_url is None:
            self.note("no camera to calibrate")
            return
        self.note("calibration starting...")

        def go() -> None:
            ok = post_calibrate(self.calibrate_url or "")
            self.note("follow the prompts on the camera" if ok else "the camera did not answer")

        threading.Thread(target=go, daemon=True).start()

    def do_reset(self) -> None:
        self.reset.flash_until = time.monotonic() + 0.25
        self.on_reset()
        self.note("car reset to the start")

    def click(self, pos: tuple[int, int]) -> bool:
        if self.calibrate.hit(pos):
            self.start_calibration()
            return True
        if self.reset.hit(pos):
            self.do_reset()
            return True
        if self.on_lane is not None and self.lane.hit(pos):
            self.on_lane()
            return True
        return False

    def note(self, s: str, seconds: float = 4.0) -> None:
        self._note, self._note_until = s, time.monotonic() + seconds

    def close(self) -> None:
        if self.reader is not None:
            self.reader.stop()

    # drawing ---------------------------------------------------------------------------------
    @staticmethod
    def panel_width(screen_w: int) -> int:
        return max(260, min(480, screen_w // 5))

    def draw(self, surf: pygame.Surface, pi: PiState | None, cam: dict[str, Any]) -> None:
        sw, sh = surf.get_size()
        k = max(0.68, min(1.6, sh / 1080))
        if k != self.k:
            self.k = k
            self.big, self.font, self.small = (font(round(n * k)) for n in (28, 20, 16))

        def px(n: float) -> int:
            return round(n * k)

        w, pad = self.panel_width(sw), px(16)
        vw = w - 2 * pad
        vh = vw * 3 // 4
        x, y, h = sw - w - px(20), px(20), px(48) + vh + px(246 if self.on_lane else 198)
        now = time.monotonic()
        online = pi is not None and pi.online
        said, color = ALERT.get(pi.pattern, ALERT["none"]) if pi and online else ("Offline", MUTED)
        alarm = online and pi is not None and pi.pattern != "none"
        surf.blit(card(w, h, px(16), edge=color if alarm else None), (x, y))

        seq, jpeg, age, fps = self.reader.latest() if self.reader else (0, None, math.inf, 0.0)
        live = age < 2.0
        t = self.font.render("Driver camera", True, TEXT)
        surf.blit(t, t.get_rect(midleft=(x + pad, y + px(25))))
        said_live = f"{fps:.0f} fps" if live else "No signal"
        t = self.small.render(said_live, True, MUTED if live else AMBER)
        r = t.get_rect(midright=(x + w - pad, y + px(25)))
        surf.blit(t, r)
        dot(surf, RED if live else UNLIT, (r.x - px(12), y + px(25)), px(4))

        vr = pygame.Rect(x + pad, y + px(48), vw, vh)
        self._video(surf, vr, seq, jpeg, live)
        self._calibration_overlay(surf, vr, cam)

        # what the monitor sees
        face, eyes = (pi.face, pi.eyes_open) if pi else (None, None)
        facts = (
            ("Face", {True: "Visible", False: "Not seen", None: "Unknown"}[face],
             {True: GREEN, False: AMBER, None: UNLIT}[face]),
            ("Eyes", {True: "Open", False: "Shut", None: "Unknown"}[eyes],
             {True: GREEN, False: RED, None: UNLIT}[eyes]),
            ("Alert", said, color),
        )
        ry = vr.bottom + px(12)
        for label, value, c in facts:
            cy = ry + px(13)
            t = self.small.render(label, True, MUTED)
            surf.blit(t, t.get_rect(midleft=(vr.x, cy)))
            t = self.small.render(value, True, TEXT)
            r = t.get_rect(midright=(vr.right, cy))
            surf.blit(t, r)
            dot(surf, c, (r.x - px(12), cy), px(4))
            ry += px(26)

        closure = pi.closure_ms if pi and pi.closure_ms else 0.0
        frac = min(1.0, closure / CLOSURE_LIMIT_MS)
        cy = ry + px(13)
        t = self.small.render("Eyes shut", True, MUTED)
        surf.blit(t, t.get_rect(midleft=(vr.x, cy)))
        shut = f"{closure / 1000:.1f}" + (" of 8 s" if frac < 1 else " s")
        t = self.small.render(shut, True, TEXT if closure else SOFT)
        surf.blit(t, t.get_rect(midright=(vr.right, cy)))
        bar = pygame.Rect(vr.x, ry + px(30), vr.w, px(6))
        pygame.draw.rect(surf, UNLIT, bar, border_radius=px(3))
        if frac > 0:
            bar.w = max(px(6), int(bar.w * frac))
            pygame.draw.rect(surf, RED if frac > 0.5 else AMBER, bar, border_radius=px(3))

        by, bw = ry + px(52), (vr.w - px(8)) // 2
        self.lane.label = f"Lane assist: {'on' if self.lane_on else 'off'}"
        self.calibrate.rect = pygame.Rect(vr.x, by, bw, px(40))
        self.reset.rect = self.calibrate.rect.move(bw + px(8), 0)
        self.lane.rect = pygame.Rect(vr.x, by + px(48), vr.w, px(40))
        for b in (self.calibrate, self.reset, *([self.lane] if self.on_lane else [])):
            lit = b.rect.collidepoint(pygame.mouse.get_pos()) or now < b.flash_until
            surf.blit(card(b.rect.w, px(40), px(10), (72, 72, 76) if lit else RAISED, 255), b.rect)
            t, key = self.small.render(b.label, True, TEXT), self.small.render(b.key, True, SOFT)
            left = b.rect.centerx - (t.get_width() + px(10) + key.get_width()) // 2
            surf.blit(t, t.get_rect(midleft=(left, b.rect.centery)))
            if b is self.lane:
                dot(surf, GREEN if self.lane_on else UNLIT, (left - px(12), b.rect.centery), px(4))
            surf.blit(key, key.get_rect(midleft=(left + t.get_width() + px(10), b.rect.centery)))
        if now < self._note_until:
            t = self.small.render(self._note, True, TEXT)
            tag = card(t.get_width() + px(24), px(32), px(8))
            surf.blit(tag, (vr.x + px(8), vr.bottom - px(40)))
            surf.blit(t, t.get_rect(midleft=(vr.x + px(20), vr.bottom - px(24))))

    def _video(self, surf: pygame.Surface, r: pygame.Rect, seq: int, jpeg: bytes | None,
               live: bool) -> None:
        if jpeg is not None and seq != self._seq:
            try:
                img = pygame.image.load(io.BytesIO(jpeg), "frame.jpg").convert()
                iw, ih = img.get_size()
                s = min(r.w / iw, r.h / ih)
                self._img = pygame.transform.smoothscale(img, (int(iw * s), int(ih * s)))
                self._seq = seq
            except (pygame.error, ValueError):
                pass
        pygame.draw.rect(surf, (8, 8, 9), r, border_radius=6)
        if self._img is not None:
            surf.blit(self._img, self._img.get_rect(center=r.center))
        if not live:
            veil = pygame.Surface(r.size, pygame.SRCALPHA)
            veil.fill((0, 0, 0, 150))
            surf.blit(veil, r.topleft)
            msg = self.small.render("Waiting for the camera", True, SOFT)
            surf.blit(msg, msg.get_rect(center=r.center))

    def _calibration_overlay(self, surf: pygame.Surface, r: pygame.Rect,
                             cam: dict[str, Any]) -> None:
        d = cam.get("drowsiness") if isinstance(cam.get("drowsiness"), dict) else cam
        step = d.get("calibration_step") if isinstance(d, dict) else None
        if step not in CALIBRATION_TEXT:
            return
        left = d.get("calibration_left_s")
        head, sub = CALIBRATION_TEXT[step]
        veil = pygame.Surface(r.size, pygame.SRCALPHA)
        veil.fill((0, 0, 0, 150))
        surf.blit(veil, r.topleft)
        a = self.big.render(head, True, TEXT)
        surf.blit(a, a.get_rect(center=(r.centerx, r.centery - 22)))
        if isinstance(left, (int, float)):
            sub = f"{sub} {left:.0f} s"
        b = self.font.render(sub, True, TEXT)
        surf.blit(b, b.get_rect(center=(r.centerx, r.centery + 16)))
