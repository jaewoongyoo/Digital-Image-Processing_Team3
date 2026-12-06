"""Solid articulated neon gloves, rendered at real camera landmark positions."""
from math import dist

import cv2
import numpy as np

from interface.ui_theme import COLORS as C

FINGERS = ((1, 2, 3, 4), (5, 6, 7, 8), (9, 10, 11, 12),
           (13, 14, 15, 16), (17, 18, 19, 20))


def draw_virtual_hand(frame, hand):
    points = hand.get('landmarks', ())
    color = C['tap'] if hand['label'] == 'Left' else C['chord']
    if len(points) != 21:
        # Older/test input producers may only provide the palm center.
        x, y = map(int, hand['center'])
        cv2.rectangle(frame, (x - 17, y - 10), (x + 17, y + 17), C['panel'], -1)
        cv2.rectangle(frame, (x - 17, y - 10), (x + 17, y + 17), color, 2)
        for dx in (-12, -4, 4, 12):
            height = 8 if hand['shape'] == 'FIST' else 26
            cv2.line(frame, (x + dx, y), (x + dx, y - height), color, 5, cv2.LINE_AA)
        return
    points = np.clip(np.asarray(points, dtype=np.int32), (-80, -80), (719, 559))
    palm = cv2.convexHull(points[[0, 1, 5, 9, 13, 17]])
    size = max(24., min(110., dist(points[5], points[17])))
    width = max(6, round(size * .19))
    armor = tuple(int(v * .28 + 12) for v in color)
    # Rounded armor segments fill the fingers instead of displaying a skeleton.
    for finger in FINGERS:
        for first, second in zip(finger, finger[1:]):
            a, b = tuple(points[first]), tuple(points[second])
            cv2.line(frame, a, b, C['background'], width + 6, cv2.LINE_AA)
            cv2.line(frame, a, b, color, width + 3, cv2.LINE_AA)
            cv2.line(frame, a, b, armor, width, cv2.LINE_AA)
            cv2.circle(frame, a, max(3, width // 2), armor, -1, cv2.LINE_AA)
            cv2.circle(frame, a, max(3, width // 2), color, 1, cv2.LINE_AA)
        tip = tuple(points[finger[-1]])
        cv2.circle(frame, tip, max(3, width // 2), color, -1, cv2.LINE_AA)
        cv2.circle(frame, tip, 2, C['text'], -1, cv2.LINE_AA)
    cv2.fillConvexPoly(frame, palm, C['background'], cv2.LINE_AA)
    cv2.polylines(frame, [palm], True, color, 2, cv2.LINE_AA)
    center = np.mean(points[[0, 5, 9, 13, 17]], axis=0).astype(int)
    inset = (center + .76 * (palm.reshape(-1, 2) - center)).astype(np.int32)
    cv2.fillConvexPoly(frame, inset, armor, cv2.LINE_AA)
    cv2.polylines(frame, [inset], True, color, 1, cv2.LINE_AA)
    x, y = map(int, center)
    cv2.polylines(frame, [np.array([(x - 8, y), (x, y - 7), (x + 8, y), (x, y + 7)])],
                  True, C['text'] if hand['shape'] == 'FIST' else color, 2, cv2.LINE_AA)
    wrist = tuple(points[0])
    cv2.circle(frame, wrist, max(6, width), color, 2, cv2.LINE_AA)
