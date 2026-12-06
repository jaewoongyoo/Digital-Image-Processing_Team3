"""Stateful pose policy adapted from add-HandMotion's test_hand_shape.py.

Source: 26d912e (changook). Pose classification does not award game points.
"""
from math import dist

FIST_ENTRY_SECONDS = .06
FIST_RELEASE_SECONDS = .10
POSE_MEMORY_SECONDS = .20
DOWNSTROKE_SPEED = 180  # Teammate's dy > 6 at 30 FPS, expressed per second.


def evaluate_fist(landmarks, already_fist=False):
    points = landmarks.landmark
    wrist, base = points[0], points[9]
    def position(point):
        return point.x, point.y, point.z

    size = max(dist(position(base), position(wrist)), 1e-6)
    mcp_threshold = 1.85 if already_fist else 1.48
    base_threshold = 1.25 if already_fist else .98
    wrist_threshold = 1.55 if already_fist else 1.30
    folded = 0
    for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
        a, b, c = points[mcp], points[pip], points[tip]
        ratio_mcp = dist(position(c), position(a)) / max(dist(position(b), position(a)), 1e-6)
        ratio_base = dist(position(c), position(base)) / size
        ratio_wrist = dist(position(c), position(wrist)) / size
        if ratio_mcp < mcp_threshold or (ratio_base < base_threshold and ratio_wrist < wrist_threshold):
            folded += 1
    return folded >= (2 if already_fist else 3)


class HandShapeFilter:
    def __init__(self):
        self.states = {}

    def update(self, label, landmarks, center_y, timestamp):
        state = self.states.get(label)
        if state is None or timestamp - state['time'] > POSE_MEMORY_SECONDS:
            state = dict(shape='UNKNOWN', y=center_y, time=timestamp, pending=None)
            self.states[label] = state
        dt = timestamp - state['time']
        speed = (center_y - state['y']) / dt if dt > 0 else 0.
        state.update(y=center_y, time=timestamp)
        fist = state['shape'] == 'FIST'
        detected = evaluate_fist(landmarks, fist)
        # Preserve a known OPEN hand through a stroke. Never invent OPEN for a
        # newly acquired closed hand just because it is moving downward.
        if state['shape'] == 'OPEN' and speed > DOWNSTROKE_SPEED:
            detected = False
        target = 'FIST' if detected else 'OPEN'
        if target == state['shape']:
            state['pending'] = None
        elif not fist and not detected:
            state.update(shape='OPEN', pending=None)
        else:
            if state['pending'] is None:
                state['pending'] = timestamp
            delay = FIST_RELEASE_SECONDS if fist else FIST_ENTRY_SECONDS
            if timestamp - state['pending'] >= delay - 1e-9:
                state.update(shape=target, pending=None)
        return state['shape']

    def expire(self, timestamp):
        self.states = {label: state for label, state in self.states.items()
                       if timestamp - state['time'] <= POSE_MEMORY_SECONDS}
