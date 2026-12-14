"""Cached portrait lighting and local additive bloom for the webcam stage."""
from functools import lru_cache

import cv2
import numpy as np

from interface.ui_theme import COLORS as C, NOTE_HORIZON_Y
from interface.note_motion import project_x
from settings import HIT_Y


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
    return np.repeat(visibility, 3, axis=2), tint * (1 - visibility)


def portrait_background(frame):
    visibility, tint = portrait_lighting()
    lit = cv2.multiply(frame, visibility, dtype=cv2.CV_32F)
    return cv2.add(lit, tint, dtype=cv2.CV_8U)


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


def combo_sparks(frame, tier, age):
    progress = age / (.23 + .02 * tier)
    if not 0 <= progress < 1:
        return
    hud = frame[:64]
    trails = np.zeros_like(hud)
    distance = 1 - (1 - progress) ** 3
    intensity = (1 - progress) ** 1.3
    for side in (-1, 1):
        color = C['chord'] if tier == 3 and side == 1 else C['tap']
        for index in range(4 + tier):
            spread = index - (3 + tier) / 2
            x = round(320 + side * (34 + distance * (27 + 8 * index + 7 * tier)))
            y = round(38 + spread * (3 + 4 * distance))
            length = round(4 + (9 + 4 * tier + index) * (1 - progress))
            start = (x - side * length, round(y - spread * 1.5))
            trail = tuple(round(value * intensity * .65) for value in color)
            core = tuple(round(value * intensity) for value in C['text'])
            cv2.line(trails, start, (x, y), trail, 2, cv2.LINE_AA)
            cv2.line(trails, ((start[0] + x) // 2, (start[1] + y) // 2),
                     (x, y), core, 1, cv2.LINE_AA)
            glow(hud, x, y, 13, 6, color, (.55 + .13 * tier) * intensity)
    cv2.add(hud, trails, dst=hud)


def combo_rails(frame, tier, opacity, wave_age=float('inf'), hit_age=float('inf'), *, wave_count=0):
    for edge, side in ((0, 1), (639, -1)):
        color = C['chord'] if tier == 3 and side == -1 else C['tap']
        x = edge + side * 6
        for y in (110, 235, 360):
            glow(frame, x, y, 20, 100, color, (.13 + .12 * tier) * opacity)
        progress = hit_age / .20
        if 0 <= progress < 1:
            y = round(68 + 185 * (1 - (1 - progress) ** 2))
            glow(frame, x + side * 7, y, 4, 25, color, (.25 + .12 * tier) * (1 - progress))
        for index in range(wave_count):
            progress = (wave_age - .055 * index) / .32
            if 0 <= progress < 1:
                y = round(62 + 370 * progress ** 1.45)
                strength = (1 - progress ** 2) * (1 - .18 * index)
                wave_x = x + side * (3 + 4 * index)
                glow(frame, wave_x, y - 20, 11, 50, color, .95 * strength)
                glow(frame, wave_x, y, 3, 15, C['text'], strength)


def combo_track(frame, tier, opacity, wave_age, wave_count):
    """Keep the combo cue in the player's sightline near the judgement pads."""
    rails = np.zeros_like(frame)
    top, bottom = NOTE_HORIZON_Y + 10, HIT_Y - 16
    progress = wave_age / .50
    pulse = (1 - progress) ** 1.4 if 0 <= progress < 1 else 0.
    for side, edge in ((-1, 0), (1, 640)):
        color = C['chord'] if tier == 3 and side == 1 else C['tap']
        rail = np.array([(project_x(edge, y) - side * 3, y) for y in (top, bottom)])
        energy = (.15 + .09 * tier) * opacity
        cv2.polylines(rails, [rail], False, tuple(round(v * energy) for v in color),
                      2 + tier, cv2.LINE_AA)
        if pulse:
            bright = min(1., pulse * (.70 + .13 * wave_count))
            cv2.polylines(rails, [rail], False, tuple(round(v * bright) for v in color),
                          5 + wave_count, cv2.LINE_AA)
            reach = 1 - (1 - progress) ** 3
            x = round(320 + side * (45 + 246 * reach))
            y = HIT_Y - 20
            trail_x = x - side * (38 + wave_count * 10)
            cv2.line(rails, (trail_x, y), (x, y),
                     tuple(round(v * bright) for v in color), 4, cv2.LINE_AA)
            glow(rails, x, y, 40, 13, color, bright)
            for index in range(wave_count):
                point = x - side * (6 + index * 18)
                chevron = np.array([(point - side * 9, y - 6), (point, y),
                                    (point - side * 9, y + 6)])
                cv2.polylines(rails, [chevron], False, tuple(round(v * bright) for v in C['text']),
                              1, cv2.LINE_AA)
    cv2.add(frame, rails, dst=frame)


def stage_trim(frame, stamp):
    top = NOTE_HORIZON_Y
    # Lane surfaces, rails and note centers share one perspective projection.
    for lane in (0, 2):
        left, right = lane * 160, (lane + 1) * 160
        polygon = np.array([(project_x(left, top), top), (project_x(right, top), top),
                            (right, HIT_Y), (right, 457), (left, 457), (left, HIT_Y)])
        tint = frame.copy()
        cv2.fillPoly(tint, [polygon], C['panel'], cv2.LINE_AA)
        cv2.addWeighted(frame, .90, tint, .10, 0, dst=frame)
    for x in (0, 160, 320, 480, 640):
        rail = np.array([(project_x(x, top), top), (x, HIT_Y), (x, 479)])
        color = C['tap'] if x == 0 else C['chord'] if x == 640 else C['lane']
        cv2.polylines(frame, [rail], False, (65, 48, 38), 3, cv2.LINE_AA)
        cv2.polylines(frame, [rail], False, color, 1, cv2.LINE_AA)
        y = 82 + int(stamp * 42 + x) % 315
        cv2.line(frame, (project_x(x, y), y), (project_x(x, y + 20), y + 20),
                 C['tap'], 1, cv2.LINE_AA)
    cv2.line(frame, (project_x(0, top), top), (project_x(640, top), top), C['lane'], 1)
    for side, color in ((0, C['tap']), (639, C['chord'])):
        glow(frame, side, 420, 100, 58, color, .27)
    # A shallow floor stays entirely below the playable note field.
    for y in (449, 459, 477):
        cv2.line(frame, (0, y), (639, y), C['lane'], 1, cv2.LINE_AA)
    for x in range(0, 641, 80):
        cv2.line(frame, (x, 449), (x, 479), C['lane'], 1, cv2.LINE_AA)
