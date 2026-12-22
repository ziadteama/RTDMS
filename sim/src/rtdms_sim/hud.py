"""Heads-up display: speed and inputs, DMS link status, the banner, the car-actions list, the
voice subtitle and the eyes-on-the-road warning."""

from __future__ import annotations

from dataclasses import dataclass

import pygame

from .bridge import PiState
from .controller import Controls

WHITE, GREY, DIM = (255, 255, 255), (200, 200, 200), (80, 80, 80)


@dataclass(frozen=True, slots=True)
class Banner:
    title: str
    detail: str
    color: tuple[int, int, int]


class Hud:
    def __init__(self) -> None:
        self.big = pygame.font.SysFont("consolas", 40, bold=True)
        self.mid = pygame.font.SysFont("consolas", 26, bold=True)
        self.small = pygame.font.SysFont("consolas", 18)
        self.label = pygame.font.SysFont("segoeui", 19, bold=True)
        self.value = pygame.font.SysFont("segoeui", 19)
        self.caption = pygame.font.SysFont("segoeui", 26, bold=True)
        self.huge = pygame.font.SysFont("segoeui", 64, bold=True)
        self.right_panel_w = 0  # driver-cam panel width (0 = none), set by the app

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

    def draw_actions(
        self, surf: pygame.Surface, items: list[tuple[str, str, tuple[int, int, int]]]
    ) -> None:
        """CAR ACTIONS: every system acting now, above the driving panel."""
        if not items:
            return
        h = surf.get_height()
        rows = 30 * len(items)
        box = pygame.Rect(16, h - 186 - 16 - (44 + rows), 460, 44 + rows)
        self.panel(surf, box, alpha=185)
        pygame.draw.rect(surf, (240, 140, 30), (box.x, box.y, 5, box.h))
        self.text(surf, "CAR ACTIONS", (box.x + 18, box.y + 10), self.label, WHITE)
        for i, (what, state, color) in enumerate(items):
            y = box.y + 42 + 30 * i
            pygame.draw.circle(surf, color, (box.x + 24, y + 11), 6)
            self.text(surf, what, (box.x + 38, y), self.label, WHITE)
            self.text(surf, state, (box.x + 178, y), self.value, color)

    def free_span(self, surf: pygame.Surface) -> tuple[int, int]:
        """(left, right) of the road view between the left panels and the driver-cam panel."""
        w = surf.get_width()
        return 392, w - self.right_panel_w - 32 if self.right_panel_w else w - 16

    def draw_caption(self, surf: pygame.Surface, text: str) -> None:
        """What the voice is saying, as a subtitle at the bottom, between the side panels."""
        h = surf.get_height()
        left, right = self.free_span(surf)
        width = right - left - 90
        words, lines, line = text.split(), [], ""
        for word in words:
            trial = f"{line} {word}".strip()
            if line and self.caption.size(trial)[0] > width:
                lines.append(line)
                line = word
            else:
                line = trial
        lines.append(line)
        rendered = [self.caption.render(ln, True, WHITE) for ln in lines]
        bw = max(r.get_width() for r in rendered) + 90
        bh = 34 * len(rendered) + 18
        box = pygame.Rect((left + right - bw) // 2, h - 24 - bh, bw, bh)
        self.panel(surf, box, alpha=200)
        cx, cy = box.x + 32, box.y + bh // 2  # speaker icon
        pygame.draw.rect(surf, WHITE, (cx - 12, cy - 6, 8, 12))
        pygame.draw.polygon(
            surf, WHITE, [(cx - 4, cy - 6), (cx + 6, cy - 14), (cx + 6, cy + 14), (cx - 4, cy + 6)]
        )
        for i, r in enumerate(rendered):
            surf.blit(r, (box.x + 62, box.y + 9 + 34 * i))

    def draw_gaze(self, surf: pygame.Surface, now: float) -> None:
        """Looking away: a flashing amber frame and a big warning across the road view."""
        w, h = surf.get_size()
        on = int(now * 3) % 2 == 0
        color = (255, 170, 0) if on else (200, 60, 20)
        for i in range(4):  # 24 px frame
            pygame.draw.rect(surf, color, (i * 6, i * 6, w - 12 * i, h - 12 * i), 6)
        left, right = self.free_span(surf)
        title = self.huge.render("LOOK AT THE ROAD", True, color)
        if title.get_width() > right - left - 40:  # small window: shrink to the free road view
            k = (right - left - 40) / title.get_width()
            title = pygame.transform.smoothscale(
                title, (int(title.get_width() * k), int(title.get_height() * k))
            )
        sub = self.label.render("You are looking away from the road", True, WHITE)
        bw = max(title.get_width(), sub.get_width()) + 60
        box = pygame.Rect((left + right - bw) // 2, int(h * 0.36), bw, title.get_height() + 56)
        self.panel(surf, box, alpha=170)
        surf.blit(title, title.get_rect(midtop=(box.centerx, box.y + 10)))
        surf.blit(sub, sub.get_rect(midbottom=(box.centerx, box.bottom - 10)))
