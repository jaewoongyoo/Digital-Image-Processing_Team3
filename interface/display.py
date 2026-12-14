"""Keep drawing and input in game coordinates regardless of window size."""
import sys

import pygame
from pygame._sdl2.video import Window

from settings import DISPLAY_HEIGHT, DISPLAY_WIDTH


def work_area():
    """Return the primary desktop bounds excluding the Windows taskbar."""
    if sys.platform == 'win32' and pygame.display.get_driver() == 'windows':
        import ctypes
        from ctypes.wintypes import RECT

        rect = RECT()
        spi_getworkarea = 0x0030
        if ctypes.windll.user32.SystemParametersInfoW(spi_getworkarea, 0, ctypes.byref(rect), 0):
            return rect.left, rect.top, rect.right - rect.left, rect.bottom - rect.top
    width, height = pygame.display.get_desktop_sizes()[0]
    return 0, 0, width, height - 48


def window_layout(size=(640, 480)):
    """Fit the client area with room for the title bar, borders and bottom gap."""
    width, height = size
    left, top, available_w, available_h = work_area()
    scale = min(DISPLAY_WIDTH / 640, DISPLAY_HEIGHT / 480,
                (available_w - 40) / width, (available_h - 72) / height)
    # Use exact 4:3 dimensions for the main game window.
    if size == (640, 480):
        unit = max(1, int(160 * scale))
        w, h = 4 * unit, 3 * unit
    else:
        w, h = round(width * scale), round(height * scale)
    x = left + (available_w - w) // 2
    y = top + 8 + (available_h - h - 72) // 2
    return (w, h), (x, y)


def open_canvas(size=(640, 480)):
    dimensions, (x, y) = window_layout(size)
    window = pygame.display.set_mode(dimensions)
    if pygame.display.get_driver() == 'windows':
        # SDL positions the client area, while OpenCV positions the outer frame.
        Window.from_display_module().position = (x, y + 40)
    return pygame.Surface(size, depth=window)


def present(canvas):
    window = pygame.display.get_surface()
    pygame.transform.scale(canvas, window.get_size(), window)
    pygame.display.flip()


def game_position(pos):
    width, height = pygame.display.get_window_size()
    return pos[0] * 640 // width, pos[1] * 480 // height
