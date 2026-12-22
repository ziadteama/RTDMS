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

WHITE, GREY, DIM = (255, 255, 255), (190, 196, 205), (110, 116, 128)
GLASS, EDGE = (12, 16, 24), (60, 70, 86)
GREEN, AMBER, RED, BLUE = (70, 210, 120), (240, 160, 40), (225, 55, 55), (80, 150, 255)
ALERT_COLOR = {
    "none": GREEN,
    "short_beep": (230, 200, 40),
    "repeated": (240, 140, 30),
    "continuous": (235, 90, 30),
    "max": RED,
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
    def __init__(self, label: str, key: str, color: tuple[int, int, int]) -> None:
        self.label, self.key, self.color = label, key, color
        self.rect = pygame.Rect(0, 0, 0, 0)
        self.flash_until = 0.0

    def hit(self, pos: tuple[int, int]) -> bool:
        if self.rect.collidepoint(pos):
            self.flash_until = time.monotonic() + 0.25
            return True
        return False


class DriverCam:
    """The right-hand panel: viewfinder, alert glow, eye-closure meter, calibration coach,
    buttons. `on_calibrate` / `on_reset` run when a button is clicked (or K / R pressed)."""

    def __init__(
        self,
        stream_url: str | None,
        calibrate_url: str | None,
        on_reset: Callable[[], None],
        reader: MjpegReader | None = None,
    ) -> None:
        self.reader = reader or (MjpegReader(stream_url) if stream_url else None)
        self.calibrate_url, self.on_reset = calibrate_url, on_reset
        self.title = pygame.font.SysFont("segoeui", 20, bold=True)
        self.font = pygame.font.SysFont("segoeui", 17)
        self.small = pygame.font.SysFont("segoeui", 14)
        self.big = pygame.font.SysFont("segoeui", 30, bold=True)
        self.calibrate = Button("Calibrate", "K", BLUE)
        self.reset = Button("Reset", "R", AMBER)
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
        return False

    def note(self, s: str, seconds: float = 4.0) -> None:
        self._note, self._note_until = s, time.monotonic() + seconds

    def close(self) -> None:
        if self.reader is not None:
            self.reader.stop()

    # drawing ---------------------------------------------------------------------------------
    @staticmethod
    def panel_width(screen_w: int) -> int:
        return max(300, min(440, screen_w // 4))

    def draw(self, surf: pygame.Surface, pi: PiState | None, cam: dict[str, Any]) -> None:
        sw, sh = surf.get_size()
        w = self.panel_width(sw)
        vh = w * 3 // 4
        x, y = sw - w - 16, 250
        h = 40 + vh + 112 + 56
        if y + h > sh - 10:  # small window: slide up over the status box
            y = max(10, sh - h - 10)
        now = time.monotonic()
        color = ALERT_COLOR.get(pi.pattern if pi and pi.online else "none", GREEN)
        if pi is None or not pi.online:
            color = DIM

        self._glass(surf, pygame.Rect(x, y, w, h), color, now)
        # header: LIVE dot (pulses), title, stream fps
        seq, jpeg, age, fps = self.reader.latest() if self.reader else (0, None, math.inf, 0.0)
        live = age < 2.0
        pulse = 0.5 + 0.5 * math.sin(now * 5.0)
        dot = (int(120 + 135 * pulse), 40, 40) if live else DIM
        pygame.draw.circle(surf, dot, (x + 20, y + 20), 6)
        surf.blit(self.title.render("DRIVER CAM", True, WHITE), (x + 34, y + 7))
        status = f"LIVE  {fps:4.1f} fps" if live else "NO SIGNAL"
        t = self.small.render(status, True, GREY if live else AMBER)
        surf.blit(t, (x + w - t.get_width() - 14, y + 12))

        # video with viewfinder brackets
        vr = pygame.Rect(x + 12, y + 38, w - 24, vh - 24)
        self._video(surf, vr, seq, jpeg, live)
        self._brackets(surf, vr, color)
        self._calibration_overlay(surf, vr, cam)

        # readouts: face / eyes / alert chips, then the eye-closure meter
        cy = vr.bottom + 10
        face = pi.face if pi else None
        eyes = pi.eyes_open if pi else None
        chips = [
            ("FACE", {True: "yes", False: "none", None: "?"}[face], GREEN if face else AMBER),
            ("EYES", {True: "open", False: "shut", None: "?"}[eyes], GREEN if eyes else RED),
            ("ALERT", (pi.pattern if pi and pi.online else "offline").replace("_", " "), color),
        ]
        cx = vr.x
        cw = (vr.w - 16) // 3
        for label, value, c in chips:
            r = pygame.Rect(cx, cy, cw, 44)
            pygame.draw.rect(surf, (24, 30, 42), r, border_radius=8)
            pygame.draw.rect(surf, c, (r.x, r.y + 8, 3, r.h - 16), border_radius=2)
            surf.blit(self.small.render(label, True, DIM), (r.x + 10, r.y + 4))
            surf.blit(self.font.render(value, True, WHITE), (r.x + 10, r.y + 20))
            cx += cw + 8
        my = cy + 54
        closure = pi.closure_ms if pi and pi.closure_ms else 0.0
        frac = min(1.0, closure / CLOSURE_LIMIT_MS)
        bar = pygame.Rect(vr.x, my + 18, vr.w, 10)
        pygame.draw.rect(surf, (32, 38, 50), bar, border_radius=5)
        if frac > 0:
            fill = RED if frac >= 1 else AMBER if frac > 0.4 else GREEN
            pygame.draw.rect(surf, fill, (bar.x, bar.y, max(6, int(bar.w * frac)), bar.h),
                             border_radius=5)
        label = (f"eyes shut {closure / 1000:.1f} s / 8 s" if closure
                 else "eyes shut 0.0 s / 8 s  (car pulls over at 8 s)")
        surf.blit(self.small.render(label, True, GREY), (vr.x, my))

        # buttons
        by = my + 40
        bw = (vr.w - 10) // 2
        mouse = pygame.mouse.get_pos()
        for i, b in enumerate((self.calibrate, self.reset)):
            b.rect = pygame.Rect(vr.x + i * (bw + 10), by, bw, 40)
            hover = b.rect.collidepoint(mouse)
            flash = now < b.flash_until
            base = b.color if (hover or flash) else (30, 36, 48)
            pygame.draw.rect(surf, base, b.rect, border_radius=10)
            pygame.draw.rect(surf, b.color, b.rect, 2, border_radius=10)
            txt = self.font.render(b.label, True, WHITE)
            key = self.small.render(b.key, True, (20, 20, 20))
            kr = pygame.Rect(0, 0, 22, 22)
            total = txt.get_width() + 8 + kr.w
            tx = b.rect.centerx - total // 2
            surf.blit(txt, (tx, b.rect.centery - txt.get_height() // 2))
            kr.topleft = (tx + txt.get_width() + 8, b.rect.centery - 11)
            pygame.draw.rect(surf, (225, 228, 235), kr, border_radius=5)
            surf.blit(key, key.get_rect(center=kr.center))
        if now < self._note_until:
            n = self.small.render(self._note, True, GREY)
            surf.blit(n, (vr.x, by + 46))

    def _glass(self, surf: pygame.Surface, r: pygame.Rect, color: tuple[int, int, int],
               now: float) -> None:
        glow = pygame.Surface((r.w + 24, r.h + 24), pygame.SRCALPHA)
        strength = 70 if color in (GREEN, DIM) else int(90 + 70 * (0.5 + 0.5 * math.sin(now * 6)))
        for i, a in enumerate((strength // 4, strength // 2, strength)):
            pygame.draw.rect(glow, (*color, a), glow.get_rect().inflate(-8 * i, -8 * i),
                             width=3, border_radius=18)
        surf.blit(glow, (r.x - 12, r.y - 12))
        panel = pygame.Surface(r.size, pygame.SRCALPHA)
        pygame.draw.rect(panel, (*GLASS, 215), panel.get_rect(), border_radius=14)
        surf.blit(panel, r.topleft)
        pygame.draw.rect(surf, EDGE, r, 1, border_radius=14)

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
        pygame.draw.rect(surf, (6, 8, 12), r, border_radius=8)
        if self._img is not None:
            surf.blit(self._img, self._img.get_rect(center=r.center))
        if not live:
            veil = pygame.Surface(r.size, pygame.SRCALPHA)
            veil.fill((0, 0, 0, 150))
            surf.blit(veil, r.topleft)
            msg = self.font.render("waiting for the camera stream...", True, GREY)
            surf.blit(msg, msg.get_rect(center=r.center))

    def _brackets(self, surf: pygame.Surface, r: pygame.Rect, color: tuple[int, int, int]) -> None:
        n, t = 22, 3
        for cx, cy, dx, dy in ((r.left, r.top, 1, 1), (r.right - 1, r.top, -1, 1),
                               (r.left, r.bottom - 1, 1, -1), (r.right - 1, r.bottom - 1, -1, -1)):
            pygame.draw.line(surf, color, (cx, cy), (cx + dx * n, cy), t)
            pygame.draw.line(surf, color, (cx, cy), (cx, cy + dy * n), t)

    def _calibration_overlay(self, surf: pygame.Surface, r: pygame.Rect,
                             cam: dict[str, Any]) -> None:
        d = cam.get("drowsiness") if isinstance(cam.get("drowsiness"), dict) else cam
        step = d.get("calibration_step") if isinstance(d, dict) else None
        if step not in CALIBRATION_TEXT:
            return
        left = d.get("calibration_left_s")
        head, sub = CALIBRATION_TEXT[step]
        veil = pygame.Surface(r.size, pygame.SRCALPHA)
        veil.fill((10, 30, 70, 150))
        surf.blit(veil, r.topleft)
        a = self.big.render(head, True, WHITE)
        surf.blit(a, a.get_rect(center=(r.centerx, r.centery - 22)))
        if isinstance(left, (int, float)):
            sub = f"{sub} {left:.0f} s"
        b = self.font.render(sub, True, (210, 225, 255))
        surf.blit(b, b.get_rect(center=(r.centerx, r.centery + 16)))
