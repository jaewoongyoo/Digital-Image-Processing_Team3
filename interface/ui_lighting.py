"""Cached portrait lighting and local additive bloom for the webcam stage."""
from functools import lru_cache

import cv2
import numpy as np

from interface.ui_theme import COLORS as C


@lru_cache(maxsize=1)
def portrait_lighting():
    y, x = np.mgrid[:480, :640].astype(np.float32)
    edge = np.clip(((x - 320) / 350) ** 2 + ((y - 220) / 480) ** 2, 0, 1)
    visibility = (.62 - .32 * edge)[..., None]
    tint = np.empty((480, 640, 3), np.float32)
    tint[:] = C['background']
    # Cyan / violet light is concentrated on the frame, leaving the face clear.
    for cx, cy, color in ((0, 320, C['tap']), (640, 250, C['chord'])):
        light = np.exp(-((x - cx) / 105) ** 2 - ((y - cy) / 270) ** 2)
        tint += light[..., None] * np.array(color, np.float32) * .16
    return visibility, tint * (1 - visibility)


def portrait_background(frame):
    visibility, tint = portrait_lighting()
    return np.clip(frame.astype(np.float32) * visibility + tint, 0, 255).astype(np.uint8)


@lru_cache(maxsize=128)
def glow_sprite(rx, ry, color):
    y, x = np.mgrid[-ry:ry + 1, -rx:rx + 1].astype(np.float32)
    alpha = np.exp(-3 * ((x / rx) ** 2 + (y / ry) ** 2))
    return (alpha[..., None] * np.array(color)).astype(np.uint8)


def glow(frame, x, y, rx, ry, color, strength=1.):
    """Add a clipped, cached soft light without a full-frame blur."""
    left, top = max(0, x - rx), max(0, y - ry)
    right, bottom = min(frame.shape[1], x + rx + 1), min(frame.shape[0], y + ry + 1)
    if right <= left or bottom <= top:
        return
    sprite = glow_sprite(rx, ry, tuple(color))
    crop = sprite[top - y + ry:bottom - y + ry, left - x + rx:right - x + rx]
    roi = frame[top:bottom, left:right]
    cv2.addWeighted(roi, 1., crop, max(0., strength), 0, dst=roi)


def stage_trim(frame, stamp):
    for x in (160, 320, 480):
        cv2.line(frame, (x, 78), (x, 454), (65, 48, 38), 3, cv2.LINE_AA)
        cv2.line(frame, (x, 78), (x, 454), C['lane'], 1, cv2.LINE_AA)
        y = 82 + int(stamp * 42 + x) % 315
        cv2.line(frame, (x, y), (x, y + 20), C['tap'], 1, cv2.LINE_AA)
    for side, color in ((0, C['tap']), (639, C['chord'])):
        glow(frame, side, 420, 100, 58, color, .27)
        cv2.line(frame, (side, 80), (side, 452), color, 1, cv2.LINE_AA)
    for y in (449, 459, 477):
        cv2.line(frame, (0, y), (639, y), C['lane'], 1, cv2.LINE_AA)
    for x in range(-160, 801, 80):
        cv2.line(frame, (320 + (x - 320) * 3 // 4, 449), (x, 479), C['lane'], 1, cv2.LINE_AA)