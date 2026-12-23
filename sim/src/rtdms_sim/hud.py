"""Heads-up display, laid out like a car: the instrument cluster low in the middle (over the
bonnet), what the car is doing on the left, warnings and the voice subtitle over the sky.

Text is Bahnschrift, the road-sign face that ships with Windows (its regular weight only: pygame
fakes bold by smearing, and picks the Light file for "segoeui"). Sizes scale with the window.
"""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass
from functools import lru_cache

import pygame

from .bridge import PiState
from .controller import Controls
from .reactions import Reaction

Color = tuple[int, int, int]

CARD, RAISED = (20, 20, 21), (46, 46, 49)
TEXT, SOFT, MUTED, UNLIT = (237, 237, 237), (170, 170, 175), (133, 133, 139), (62, 62, 66)
AMBER, GREEN, RED = (255, 176, 32), (76, 195, 138), (229, 72, 77)
INK = (22, 18, 10)  # text on a light sign
CARD_ALPHA = 224
SS = 3  # shapes are drawn this much larger, then smoothed down (pygame.draw has jagged edges)

GAUGE_MAX_KMH = 200
GAUGE_START, GAUGE_SWEEP = 225.0, 270.0  # degrees; clockwise from the lower left


def font(size: int) -> pygame.font.Font:
    return pygame.font.SysFont("bahnschrift,segoeuisemibold,arial", size)


def smooth(size: tuple[int, int], paint: Callable[[pygame.Surface, int], None]) -> pygame.Surface:
    """`paint(surface, factor)` drawn at SS times the size and scaled down: anti-aliased."""
    big = pygame.Surface((size[0] * SS, size[1] * SS), pygame.SRCALPHA)
    paint(big, SS)
    return pygame.transform.smoothscale(big, size)


@lru_cache(maxsize=128)
def card(
    w: int,
    h: int,
    radius: int = 14,
    color: Color = CARD,
    alpha: int = CARD_ALPHA,
    edge: Color | None = None,
) -> pygame.Surface:
    """A rounded panel; `edge` draws a 2 px coloured border."""

    def paint(s: pygame.Surface, k: int) -> None:
        if edge is not None:
            pygame.draw.rect(s, (*edge, 255), s.get_rect(), border_radius=radius * k)
            inner = s.get_rect().inflate(-4 * k, -4 * k)
            pygame.draw.rect(s, (*color, alpha), inner, border_radius=(radius - 2) * k)
        else:
            pygame.draw.rect(s, (*color, alpha), s.get_rect(), border_radius=radius * k)

    return smooth((w, h), paint)


@lru_cache(maxsize=64)
def _dot(d: int, color: Color) -> pygame.Surface:
    def paint(s: pygame.Surface, _: int) -> None:
        pygame.draw.circle(s, color, s.get_rect().center, s.get_width() / 2)

    return smooth((d, d), paint)


def dot(surf: pygame.Surface, color: Color, center: tuple[int, int], r: int) -> None:
    d = _dot(2 * r + 1, color)
    surf.blit(d, d.get_rect(center=center))


def on_arc(cx: float, cy: float, r: float, kmh: float) -> tuple[float, float]:
    a = math.radians(GAUGE_START - GAUGE_SWEEP * max(0.0, min(1.0, kmh / GAUGE_MAX_KMH)))
    return cx + r * math.cos(a), cy - r * math.sin(a)


def band(
    cx: float, cy: float, r0: float, r1: float, lo: float, hi: float
) -> list[tuple[float, float]]:
    """Polygon of the gauge ring between two speeds."""
    n = max(2, int(abs(hi - lo) / 2) + 1)
    vs = [lo + (hi - lo) * i / n for i in range(n + 1)]
    return [on_arc(cx, cy, r1, v) for v in vs] + [on_arc(cx, cy, r0, v) for v in reversed(vs)]


@lru_cache(maxsize=64)
def telltale(name: str, size: int, color: Color) -> pygame.Surface:
    """Dashboard warning lights, drawn on a 24-unit grid."""

    def paint(s: pygame.Surface, _: int) -> None:
        u = s.get_width() / 24

        def pts(*p: tuple[float, float]) -> list[tuple[float, float]]:
            return [(x * u, y * u) for x, y in p]

        w = max(1, round(2 * u))
        if name == "hazard":
            pygame.draw.polygon(s, color, pts((12, 2), (23, 21), (1, 21)), w)
            pygame.draw.polygon(s, color, pts((12, 8), (17.5, 18), (6.5, 18)), w)
        elif name == "right":
            pygame.draw.polygon(
                s, color, pts((2, 9), (12, 9), (12, 4), (22, 12), (12, 20), (12, 15), (2, 15))
            )
        elif name == "lane":  # a car's wheel between two lane lines
            pygame.draw.polygon(s, color, pts((6, 3), (8, 3), (4, 21), (1, 21)))
            pygame.draw.polygon(s, color, pts((16, 3), (18, 3), (23, 21), (20, 21)))
            pygame.draw.circle(s, color, (12 * u, 13 * u), 4.5 * u, w)
        elif name == "park":
            pygame.draw.circle(s, color, (12 * u, 12 * u), 9 * u, w)
            f = font(int(13 * u)).render("P", True, color)
            s.blit(f, f.get_rect(center=(12 * u, 12.4 * u)))

    return smooth((size, size), paint)


@lru_cache(maxsize=8)
def limit_sign(limit: int, size: int) -> pygame.Surface:
    """The round road sign: red ring, white face, black number."""

    def paint(s: pygame.Surface, _: int) -> None:
        c, r = s.get_rect().center, s.get_width() / 2
        pygame.draw.circle(s, (245, 245, 243), c, r)
        pygame.draw.circle(s, (200, 28, 36), c, r * 0.94)
        pygame.draw.circle(s, (245, 245, 243), c, r * 0.73)
        n = font(int(r * (0.92 if limit < 100 else 0.72))).render(str(limit), True, (16, 16, 16))
        s.blit(n, n.get_rect(center=(c[0], c[1] + r * 0.03)))

    return smooth((size, size), paint)


@lru_cache(maxsize=2)
def wheel(size: int) -> pygame.Surface:
    """A steering wheel, turned with the driver's steering."""

    def paint(s: pygame.Surface, _: int) -> None:
        c, r = s.get_rect().center, s.get_width() / 2
        pygame.draw.circle(s, SOFT, c, r * 0.96, int(r * 0.16))
        pygame.draw.circle(s, SOFT, c, r * 0.24)
        for a in (0, 180, 270):
            x, y = (
                c[0] + r * 0.88 * math.cos(math.radians(a)),
                c[1] - r * 0.88 * math.sin(math.radians(a)),
            )
            pygame.draw.line(s, SOFT, c, (x, y), int(r * 0.16))

    return smooth((size, size), paint)


@lru_cache(maxsize=2)
def phone_case(w: int, h: int, edge: int) -> pygame.Surface:
    """A phone's rounded edge with a hole for the screen."""

    def paint(s: pygame.Surface, k: int) -> None:
        r = s.get_rect()
        s.fill((0, 0, 0, 0))
        pygame.draw.rect(s, CARD, r, border_radius=3 * edge * k)
        pygame.draw.rect(
            s, (0, 0, 0, 0), r.inflate(-2 * edge * k, -2 * edge * k), border_radius=2 * edge * k
        )

    return smooth((w, h), paint)


@dataclass(frozen=True, slots=True)
class Banner:
    title: str
    detail: str
    color: Color


class Hud:
    def __init__(self, screen_h: int = 1080) -> None:
        self.k = max(0.68, min(1.6, screen_h / 1080))
        self.f_speed, self.f_title = font(self.px(76)), font(self.px(34))
        self.f_huge = font(self.px(60))
        self.f_mid, self.f_body, self.f_small = (font(self.px(n)) for n in (24, 20, 16))
        self.right_panel_w = 0  # driver-cam panel width (0 = none), set by the app
        self.details = False  # engineering read-outs (H)
        self._gauge: tuple[tuple[int, int | None], pygame.Surface] | None = None
        self._glow: dict[tuple[int, int, bool], pygame.Surface] = {}

    def px(self, n: float) -> int:
        return round(n * self.k)

    # instrument cluster ----------------------------------------------------------------------
    def draw_driving(
        self,
        surf: pygame.Surface,
        speed_kmh: float,
        c: Controls,
        gear: str,
        reaction: Reaction,
        right_blinker: bool,
        assisting: bool,
        now: float,
    ) -> None:
        px, (sw, sh) = self.px, surf.get_size()
        w, h, d = px(640), px(132), px(236)
        x, y = (sw - w) // 2, sh - h - px(20)
        surf.blit(card(w, h, px(28)), (x, y))
        cap = round(reaction.speed_cap_kmh) if reaction.speed_cap_kmh else None  # 0 = stopped
        gauge = self._gauge_face(round(speed_kmh), cap, d)
        surf.blit(gauge, (sw // 2 - d // 2, sh - d - px(12)))

        # left: gear and pedals
        gx = x + px(28)
        for g in "PRD":
            on = g == gear
            color = (AMBER if g == "R" else TEXT) if on else UNLIT
            if on:
                surf.blit(card(px(36), px(40), px(10), RAISED, 255), (gx, y + px(20)))
            t = self.f_mid.render(g, True, color)
            surf.blit(t, t.get_rect(center=(gx + px(18), y + px(41))))
            gx += px(44)
        for i, (name, v, color) in enumerate((("Gas", c.throttle, TEXT), ("Brake", c.brake, RED))):
            by = y + px(78 + 22 * i)
            t = self.f_small.render(name, True, MUTED)
            surf.blit(t, t.get_rect(midleft=(x + px(28), by + px(3))))
            r = pygame.Rect(x + px(80), by, px(76), px(6))
            pygame.draw.rect(surf, UNLIT, r, border_radius=px(3))
            if v > 0.02:
                r.w = max(px(6), int(r.w * min(1.0, v)))
                pygame.draw.rect(surf, color, r, border_radius=px(3))

        # right: the limit sign while the car caps the speed, else the wheel; then warning lights
        size, cx, cy = px(80), x + w - px(148), y + h // 2
        if cap:
            sign = limit_sign(cap, size)
            surf.blit(sign, sign.get_rect(center=(cx, cy)))
        else:
            turned = pygame.transform.rotozoom(wheel(px(56)), -c.steer * 120, 1.0)
            surf.blit(turned, turned.get_rect(center=(cx, cy)))
        blink = int(now * 3) % 2 == 0  # 1.5 Hz, like a relay
        lights = (
            ("lane", GREEN if assisting else TEXT if reaction.lane_assist else UNLIT),
            ("right", GREEN if right_blinker and blink else UNLIT),
            ("hazard", RED if reaction.hazards and blink else UNLIT),
            ("park", RED if reaction.hand_brake else UNLIT),
        )
        for i, (name, color) in enumerate(lights):
            pos = (x + w - px(92) + (i % 2) * px(36), cy - px(32) + (i // 2) * px(36))
            surf.blit(telltale(name, px(28), color), pos)

    def _gauge_face(self, kmh: int, cap: int | None, d: int) -> pygame.Surface:
        """Speedometer; redrawn only when the shown number or the cap changes."""
        if self._gauge is not None and self._gauge[0] == (kmh, cap):
            return self._gauge[1]
        over = cap is not None and kmh > cap + 2

        def paint(s: pygame.Surface, ss: int) -> None:
            c, k = d * ss / 2, ss * self.k
            r = c - 2 * k
            pygame.draw.circle(s, (*CARD, 244), (c, c), r)
            r1, r0 = r - 9 * k, r - 21 * k
            pygame.draw.polygon(s, RAISED, band(c, c, r0, r1, 0, GAUGE_MAX_KMH))
            if cap is not None:  # the part of the scale the car will not let you use
                pygame.draw.polygon(s, (92, 40, 38), band(c, c, r0, r1, cap, GAUGE_MAX_KMH))
            if kmh > 0:
                pygame.draw.polygon(s, RED if over else TEXT, band(c, c, r0, r1, 0, kmh))
            if cap is not None:
                pygame.draw.polygon(
                    s, AMBER, band(c, c, r0 - 5 * k, r1 + 5 * k, cap - 1.2, cap + 1.2)
                )
            for v in range(0, GAUGE_MAX_KMH + 1, 10):
                big = v % 40 == 0
                a, b = on_arc(c, c, r0 - 5 * k, v), on_arc(c, c, r0 - (13 if big else 9) * k, v)
                pygame.draw.line(s, SOFT if big else UNLIT, a, b, round(2 * k))

        face = smooth((d, d), paint)
        for v in range(0, GAUGE_MAX_KMH + 1, 40):
            t = self.f_small.render(str(v), True, MUTED)
            face.blit(t, t.get_rect(center=on_arc(d / 2, d / 2, d * 0.31, v)))
        n = self.f_speed.render(str(kmh), True, TEXT)
        face.blit(n, n.get_rect(center=(d // 2, round(d * 0.51))))
        u = self.f_small.render("km/h", True, SOFT)
        face.blit(u, u.get_rect(center=(d // 2, round(d * 0.72))))
        self._gauge = ((kmh, cap), face)
        return face

    # what the car is doing ---------------------------------------------------------------------
    def draw_actions(
        self, surf: pygame.Surface, items: list[tuple[str, str, Color]], right: bool = False
    ) -> None:
        """Every system acting now, bottom left, or `right` when the phone is there; nothing while
        the driver just drives."""
        if not items:
            return
        px = self.px
        row, h = px(32), px(56) + px(32) * len(items)
        states = [self.f_body.render(s.replace(" - ", ", "), True, SOFT) for _, s, _ in items]
        w = max(px(428), px(180) + max(s.get_width() for s in states) + px(20))
        x = surf.get_width() - w - px(20) if right else px(20)
        y = surf.get_height() - h - px(20)
        surf.blit(card(w, h, px(16)), (x, y))
        surf.blit(
            self.f_small.render("What the car is doing", True, MUTED), (x + px(20), y + px(16))
        )
        for i, ((what, _, color), state) in enumerate(zip(items, states, strict=True)):
            cy = y + px(44) + row * i + row // 2
            dot(surf, color, (x + px(24), cy), px(4))
            t = self.f_body.render(what, True, TEXT)
            surf.blit(t, t.get_rect(midleft=(x + px(40), cy)))
            surf.blit(state, state.get_rect(midleft=(x + px(180), cy)))

    # top left: link, dash cam, engineering ------------------------------------------------------
    def draw_status(
        self,
        surf: pygame.Surface,
        pi: PiState | None,
        dashcam: tuple[str, bool] | None,
        details: list[str],
    ) -> None:
        if pi is None:
            lines = [("No driver monitor", MUTED)]
        elif pi.online:
            lines = [("Driver monitor connected", GREEN)]
        else:
            lines = [("Driver monitor offline, the car will not react", AMBER)]
        if dashcam is not None:
            lines.append((dashcam[0], RED if dashcam[1] else MUTED))
        px = self.px
        rows = [self.f_small.render(s, True, TEXT) for s, _ in lines]
        rows += [self.f_small.render(s, True, SOFT) for s in details if self.details]
        w = max(r.get_width() for r in rows) + px(48)
        surf.blit(card(w, px(16) + px(24) * len(rows), px(12)), (px(20), px(20)))
        for i, t in enumerate(rows):
            cy = px(20) + px(8) + px(24) * i + px(12)
            if i < len(lines):
                dot(surf, lines[i][1], (px(20) + px(16), cy), px(4))
            surf.blit(t, t.get_rect(midleft=(px(20) + px(30), cy)))

    # the phone ----------------------------------------------------------------------------------
    def phone_box(self) -> pygame.Rect:
        """The phone's screen, bottom left; 390 wide at 1080p: the app's own size, so it is crisp"""
        return pygame.Rect(self.px(28), self.px(180), self.px(390), self.px(866))

    def draw_phone(
        self, surf: pygame.Surface, frame: tuple[int, bytes] | None, status: str
    ) -> None:
        r, b = self.phone_box(), self.px(8)
        if frame is not None:
            surf.blit(pygame.image.frombuffer(frame[1], r.size, "RGB"), r)
        else:
            pygame.draw.rect(surf, (8, 8, 9), r)
            words = status.split()
            half = (len(words) + 1) // 2
            for i, part in enumerate((words[:half], words[half:])):
                t = self.f_small.render(" ".join(part), True, SOFT)
                surf.blit(t, t.get_rect(center=(r.centerx, r.centery + self.px(24) * i)))
        surf.blit(phone_case(r.w + 2 * b, r.h + 2 * b, b), (r.x - b, r.y - b))

    # warnings -----------------------------------------------------------------------------------
    def fit(self, t: pygame.Surface, width: int) -> pygame.Surface:
        """Shrunk to `width` when too long (small windows)."""
        if t.get_width() <= width:
            return t
        return pygame.transform.smoothscale(t, (width, t.get_height() * width // t.get_width()))

    def draw_banner(self, surf: pygame.Surface, b: Banner | None) -> None:
        """The warning sign over the sky: what was seen, then what to do about it. The steps the
        car takes are in the panel on the left, so only the last part of the detail is kept."""
        if b is None:
            return
        px = self.px
        ink = TEXT if sum(b.color) < 330 else INK  # dark letters on amber, white on red / green
        title, _, more = b.title.partition(" - ")
        line = "  ·  ".join(
            s[:1].upper() + s[1:].rstrip(".") for s in (more, b.detail.split(" | ")[-1]) if s
        )
        room = min(px(1000), 2 * (surf.get_width() // 2 - self.right_panel_w - px(40)))
        t = self.fit(self.f_title.render(title, True, ink), room - px(64))
        d = self.fit(self.f_body.render(line, True, ink), room - px(64))
        w, h = max(t.get_width(), d.get_width(), px(360)) + px(64), px(100)
        x, y, cx = (surf.get_width() - w) // 2, px(20), surf.get_width() // 2
        surf.blit(card(w, h, px(16), b.color, 246), (x, y))
        surf.blit(t, t.get_rect(center=(cx, y + px(36))))
        surf.blit(d, d.get_rect(center=(cx, y + px(72))))

    def draw_caption(self, surf: pygame.Surface, text: str) -> None:
        """What the voice is saying, under the warning sign."""
        px, cx = self.px, surf.get_width() // 2
        width = min(px(860), 2 * (cx - self.right_panel_w - px(40)) - px(72))
        words, lines, line = text.split(), [], ""
        for word in words:
            trial = f"{line} {word}".strip()
            if line and self.f_body.size(trial)[0] > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        rows = [self.f_body.render(ln, True, TEXT) for ln in lines]
        w, h = max(r.get_width() for r in rows) + px(72), px(28) * len(rows) + px(16)
        x, y = cx - w // 2, px(132)
        surf.blit(card(w, h, px(12)), (x, y))
        ix, iy = x + px(24), y + h // 2  # speaker
        pygame.draw.polygon(
            surf,
            SOFT,
            [
                (ix - px(6), iy - px(3)),
                (ix - px(1), iy - px(3)),
                (ix + px(5), iy - px(8)),
                (ix + px(5), iy + px(8)),
                (ix - px(1), iy + px(3)),
                (ix - px(6), iy + px(3)),
            ],
        )
        for i, r in enumerate(rows):
            surf.blit(r, r.get_rect(midleft=(x + px(48), y + px(22) + px(28) * i)))

    def draw_gaze(self, surf: pygame.Surface, now: float) -> None:
        """Looking away: amber light pulsing in from the edges and a sign across the road view."""
        w, h = surf.get_size()
        on = int(now * 3) % 2 == 0
        for r in ((0, 0, w, 0), (0, h, w, 0), (0, 0, 0, h), (w, 0, 0, h)):
            self._edge(surf, r, on)
        title = self.f_huge.render("Look at the road", True, INK)
        sub = self.f_mid.render("You are looking away", True, INK)
        cx = w // 2 if not self.right_panel_w else (w - self.right_panel_w) // 2 + self.px(20)
        box = pygame.Rect(0, 0, title.get_width() + self.px(96), self.px(152))
        box.midtop = (cx, int(h * 0.3))
        surf.blit(card(box.w, box.h, self.px(20), AMBER if on else (232, 150, 20), 250), box)
        surf.blit(title, title.get_rect(center=(cx, box.y + self.px(60))))
        surf.blit(sub, sub.get_rect(center=(cx, box.y + self.px(116))))

    def _edge(self, surf: pygame.Surface, side: tuple[int, int, int, int], on: bool) -> None:
        x, y, w, h = side
        depth = self.px(90)
        key = (w, h, on)
        if key not in self._glow:
            strip = pygame.Surface((1, 64) if w else (64, 1), pygame.SRCALPHA)
            for i in range(64):
                a = int((235 if on else 90) * (1 - i / 63) ** 2)
                strip.set_at((0, i) if w else (i, 0), (*AMBER, a))
            self._glow[key] = pygame.transform.smoothscale(strip, (w, depth) if w else (depth, h))
        g = self._glow[key]
        if y:
            surf.blit(pygame.transform.flip(g, False, True), (0, y - depth))
        elif x:
            surf.blit(pygame.transform.flip(g, True, False), (x - depth, 0))
        else:
            surf.blit(g, (0, 0))

    # reversing ----------------------------------------------------------------------------------
    def draw_reversing(
        self, surf: pygame.Surface, lines: list[tuple[list[tuple[float, float]], Color]], how: str
    ) -> None:
        """Rear camera: distance lines on the ground behind the car, and which pedal does what."""
        for pts, color in lines:
            pygame.draw.lines(surf, INK, False, pts, self.px(9))
            pygame.draw.lines(surf, color, False, pts, self.px(5))
        self.note(surf, how)

    def note(self, surf: pygame.Surface, text: str) -> None:
        """A short remark above the cluster."""
        t = self.f_body.render(text, True, TEXT)
        w, h = t.get_width() + self.px(40), self.px(44)
        x, y = (surf.get_width() - w) // 2, surf.get_height() - self.px(248) - self.px(20) - h
        surf.blit(card(w, h, self.px(12)), (x, y))
        surf.blit(t, t.get_rect(center=(surf.get_width() // 2, y + h // 2)))
