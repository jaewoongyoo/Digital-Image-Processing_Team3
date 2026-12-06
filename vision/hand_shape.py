"""Stateful pose policy adapted from add-HandMotion's test_hand_shape.py.

Source: 26d912e (changook). Pose classification does not award game points.
"""
from math import hypot


def evaluate_fist(landmarks, already_fist=False):
    points = landmarks.landmark
    wrist, base = points[0], points[9]
    size = max(hypot(base.x - wrist.x, base.y - wrist.y), 1e-6)
    mcp_threshold = 1.85 if already_fist else 1.48
    base_threshold = 1.25 if already_fist else .98
    wrist_threshold = 1.55 if already_fist else 1.30
    folded = 0
    for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
        a, b, c = points[mcp], points[pip], points[tip]
        ratio_mcp = hypot(c.x - a.x, c.y - a.y) / max(hypot(b.x - a.x, b.y - a.y), 1e-6)
        ratio_base = hypot(c.x - base.x, c.y - base.y) / size
        ratio_wrist = hypot(c.x - wrist.x, c.y - wrist.y) / size
        if ratio_mcp < mcp_threshold or (ratio_base < base_threshold and ratio_wrist < wrist_threshold):
            folded += 1
    return folded >= (2 if already_fist else 3)


class HandShapeFilter:
    def __init__(self):
        self.states = {}

    def update(self, label, landmarks, center_y):
        state = self.states.setdefault(label, dict(shape='OPEN', y=center_y, release=0))
        dy = center_y - state['y']
        state['y'] = center_y
        fist = state['shape'] == 'FIST'
        detected = evaluate_fist(landmarks, fist)
        if not fist and dy > 6:
            detected = False
        if not fist and detected:
            state.update(shape='FIST', release=0)
        elif fist:
            state['release'] = 0 if detected else state['release'] + 1
            if state['release'] >= 4:
                state.update(shape='OPEN', release=0)
        return state['shape']

    def retain(self, labels):
        self.states = {label: state for label, state in self.states.items() if label in labels}
