"""Full-screen HDMI output via pygame (SDL).

On a Pi without a desktop, SDL draws straight to the screen with its kmsdrm
driver; on a desktop it opens a window, which is handy for testing on a Mac
(``display.backend: hdmi``).

The target panel is a 720x720 square LCD, so normally no rotation is needed.
``display.rotation: auto`` turns frames 90 degrees only if the screen reports
a portrait mode; set 90/180/270 explicitly if the picture comes out sideways
or upside down for your mounting. Frames are letterboxed if the screen's
resolution differs.

NOT YET TESTED ON THE PI OR THE PANEL. The panel may need custom HDMI timings
in /boot/firmware/config.txt; see docs/hardware.md.
"""

from __future__ import annotations

import logging
import os
from typing import Any, Literal

from PIL import Image

from stadium_pulse.display.base import DisplayError
from stadium_pulse.display.theme import HEIGHT, WIDTH

log = logging.getLogger(__name__)

Rotation = Literal["auto", 0, 90, 180, 270]


class HdmiSink:
    name = "hdmi"

    def __init__(self, rotation: Rotation = "auto", fullscreen: bool = True) -> None:
        self._rotation = rotation
        self._fullscreen = fullscreen
        self._pygame: Any = None
        self._screen: Any = None
        self._angle = 0

    def _open(self) -> None:
        os.environ.setdefault("PYGAME_HIDE_SUPPORT_PROMPT", "1")
        try:
            import pygame  # hardware/display library: imported here only
        except ImportError as exc:
            raise DisplayError("pygame is not installed (pip install -r requirements-pi.txt)") from exc
        try:
            pygame.display.init()
            info = pygame.display.Info()
            native_portrait = info.current_h > info.current_w
            self._angle = (90 if native_portrait else 0) if self._rotation == "auto" else self._rotation
            size = (WIDTH, HEIGHT) if self._angle in (0, 180) else (HEIGHT, WIDTH)
            if self._fullscreen:
                self._screen = pygame.display.set_mode((0, 0), pygame.FULLSCREEN)
            else:
                self._screen = pygame.display.set_mode(size)
            pygame.display.set_caption("Stadium Pulse")
            pygame.mouse.set_visible(False)
        except pygame.error as exc:
            raise DisplayError(f"could not open the screen: {exc}") from exc
        self._pygame = pygame
        log.info("hdmi screen %sx%s, rotating frames %s degrees",
                 *self._screen.get_size(), self._angle)

    async def show(self, frame: Image.Image) -> None:
        if self._screen is None:
            self._open()
        pygame = self._pygame
        try:
            pygame.event.pump()  # keeps a desktop window responsive
            if self._angle:
                frame = frame.rotate(self._angle, expand=True)
            target = self._screen.get_size()
            if frame.size != target:
                # Fit inside the screen, keeping the aspect ratio (letterbox).
                scale = min(target[0] / frame.width, target[1] / frame.height)
                size = (max(1, round(frame.width * scale)), max(1, round(frame.height * scale)))
                frame = frame.resize(size, Image.Resampling.LANCZOS)
            surface = pygame.image.frombuffer(frame.tobytes(), frame.size, "RGB")
            self._screen.fill((0, 0, 0))
            self._screen.blit(surface, ((target[0] - frame.width) // 2, (target[1] - frame.height) // 2))
            pygame.display.flip()
        except pygame.error as exc:
            raise DisplayError(f"drawing failed: {exc}") from exc

    async def close(self) -> None:
        if self._pygame is not None:
            self._pygame.display.quit()
            self._screen = None
