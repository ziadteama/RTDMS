"""Heads-up display: speed and inputs, DMS link status, and the alert / car-action banner."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from .bridge import PiState
from .controller import Controls

WHITE, GREY, DIM = (255, 255, 255), (200, 200, 200), (80, 80, 80)
PATTERN_COLOR = {
    "short_beep": (230, 200, 40),
    "repeated": (240, 140, 30),
    "continuous": (235, 90, 30),
    "max": (215, 40, 40),
}
PATTERN_TEXT = {
    "short_beep": "Attention",
    "repeated": "Drowsiness alert",
    "continuous": "Distraction alert",
    "max": "Driver not responding",
}


@dataclass(frozen=True, slots=True)
class Banner:
    title: str
    detail: str
    color: tuple[int, int, int]


def alert_banner(pi: PiState) -> Banner | None:
    """Banner for the Pi's alert alone (the car's own banner, when acting, takes priority)."""
    if not pi.online or pi.pattern == "none":
        return None
    title = "EMERGENCY - driver unresponsive" if pi.emergency else PATTERN_TEXT[pi.pattern]
    return Banner(title, ", ".join(pi.reasons), PATTERN_COLOR[pi.pattern])


class Hud:
    def __init__(self) -> None:
        self.big = pygame.font.SysFont("consolas", 40, bold=True)
        self.mid = pygame.font.SysFont("consolas", 26, bold=True)
        self.small = pygame.font.SysFont("consolas", 18)

    def text(
        self,
        surf: pygame.Surface,
        s: str,
        pos: tuple[int, int],
        font: pygame.font.Font | None = None,
        color: tuple[int, int, int] = GREY,
    ) -> None:
        surf.blit((font or self.small).render(s, True, color), pos)

    def panel(
        self,
        surf: pygame.Surface,
        rect: tuple[int, int, int, int],
        alpha: int = 140,
        color: tuple[int, int, int] = (0, 0, 0),
    ) -> None:
        p = pygame.Surface(rect[2:], pygame.SRCALPHA)
        p.fill((*color, alpha))
        surf.blit(p, rect[:2])

    def draw_driving(
        self,
        surf: pygame.Surface,
        speed_kmh: float,
        c: Controls,
        reverse: bool,
        source: str,
        cap_kmh: float | None,
        mode: str,
    ) -> None:
        h = surf.get_height()
        self.panel(surf, (16, h - 186, 360, 170))
        self.text(surf, f"{speed_kmh:4.0f} km/h", (28, h - 176), self.big, WHITE)
        if cap_kmh:  # None or 0 (stopped): nothing to show
            self.text(surf, f"limit {cap_kmh:.0f}", (270, h - 162), self.small, (240, 140, 30))
        self.text(surf, f"gear {'R' if reverse else 'D'}   {source}", (28, h - 128))
        self.text(surf, f"car: {mode}", (28, h - 106))
        self._bar(surf, 28, h - 80, c.throttle, (60, 200, 90), "THR")
        self._bar(surf, 28, h - 58, c.brake, (220, 70, 60), "BRK")
        cx = 168
        pygame.draw.rect(surf, DIM, (68, h - 36, 200, 12))
        x = cx + int(c.steer * 100)
        pygame.draw.rect(surf, (90, 160, 255), (min(cx, x), h - 36, abs(x - cx) or 2, 12))
        self.text(surf, "STR", (28, h - 38))

    def draw_status(
        self, surf: pygame.Surface, pi: PiState | None, fps: float, map_name: str, extra: list[str]
    ) -> None:
        w = surf.get_width()
        if pi is None:
            dms, color = "DMS: not connected (--pi)", GREY
        elif not pi.online:
            dms, color = "DMS: OFFLINE - car will not act", (240, 140, 30)
        else:
            dms, color = f"DMS: online  alert={pi.pattern}", (90, 220, 120)
        lines = [(dms, color)]
        if pi is not None:
            eyes = {True: "open", False: "closed", None: "unknown"}[pi.eyes_open]
            lines.append((f"eyes: {eyes}" + ("" if pi.face is not False else " (no face)"), GREY))
        lines += [(e, GREY) for e in extra]
        y = 100  # below the banner
        self.panel(surf, (w - 370, y, 362, 26 + 22 * len(lines)))
        self.text(surf, f"{fps:4.1f} fps  {map_name}", (w - 360, y + 6))
        for i, (s, c) in enumerate(lines):
            self.text(surf, s, (w - 360, y + 28 + 22 * i), color=c)

    def draw_banner(self, surf: pygame.Surface, b: Banner | None) -> None:
        if b is None:
            return
        w = surf.get_width()
        bw = min(w - 40, 900)
        x = (w - bw) // 2
        self.panel(surf, (x, 14, bw, 74), alpha=215, color=b.color)
        title = self.mid.render(b.title, True, WHITE)
        surf.blit(title, (x + (bw - title.get_width()) // 2, 22))
        detail = self.small.render(b.detail, True, WHITE)
        surf.blit(detail, (x + (bw - detail.get_width()) // 2, 58))

    def _bar(
        self,
        surf: pygame.Surface,
        x: int,
        y: int,
        v: float,
        color: tuple[int, int, int],
        label: str,
    ) -> None:
        self.text(surf, label, (x, y - 2))
        pygame.draw.rect(surf, DIM, (x + 40, y, 200, 12))
        pygame.draw.rect(surf, color, (x + 40, y, int(200 * max(0.0, min(1.0, v))), 12))
