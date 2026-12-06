"""Camera coordinates use a mirrored 640 x 480 frame."""
from settings import FIST_ZONE_TOP, HIT_Y, PALM_HIT_SPEED, RESET_Y, TAP_INPUT_Y

INPUT_MEMORY_SECONDS = .15
STRIKE_SPEED_WINDOW = .12


class GestureDetector:
    def __init__(self, hit_y=HIT_Y, reset_y=RESET_Y, min_speed=180):
        self.hit_y, self.reset_y, self.min_speed = hit_y, reset_y, min_speed
        self.ready = False
        self.previous = None
        self.speeds = []

    def update(self, point, timestamp, locked=False):
        if point is None or locked:
            self.previous = None
            self.ready = False
            self.speeds.clear()
            return None
        x, y = point
        lane = min(3, max(0, int(x // 160)))
        if y < self.reset_y:
            self.ready = True
        event = None
        if self.previous is not None:
            _, old_y, old_t = self.previous
            dt = timestamp - old_t
            if 0 < dt <= .15:
                if y < old_y:
                    self.speeds.clear()
                self.speeds.append((timestamp, (y - old_y) / dt))
            else:
                self.speeds.clear()
            self.speeds = [(stamp, speed) for stamp, speed in self.speeds
                           if timestamp - stamp <= STRIKE_SPEED_WINDOW]
            if self.ready and old_y < self.hit_y <= y:
                self.ready = False
                # Use the recent downstroke, rather than just its final frame
                # where the player often slows down near the pad.
                speed = max((speed for _, speed in self.speeds), default=0.)
                if 0 < dt <= .15 and speed >= self.min_speed:
                    event = lane
        self.previous = (x, y, timestamp)
        return event


def hand_lane(center):
    x, y = center
    if 0 <= x < 640 and FIST_ZONE_TOP <= y < 480:
        return x // 160
    return None


class HandMotionDetector:
    def __init__(self):
        self.open_hands = {}
        self.last_seen = {}
        self.missing = set()

    def update(self, hands, timestamp):
        actions = []
        seen = {hand['label'] for hand in hands}
        open_hands = {label: gesture for label, gesture in self.open_hands.items()
                      if (label in seen and label not in self.missing)
                      or timestamp - self.last_seen[label] <= INPUT_MEMORY_SECONDS}
        held_fists = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            point = hand['center']
            if shape == 'OPEN':
                strike = open_hands.get(label)
                if strike is None:
                    strike = GestureDetector(hit_y=TAP_INPUT_Y, min_speed=PALM_HIT_SPEED)
                open_hands[label] = strike
                self.last_seen[label] = timestamp
                lane = strike.update(point, timestamp)
                if lane is not None and 0 <= point[0] < 640 and 0 <= point[1] < 480:
                    actions.append(('tap', lane, label))
            elif shape == 'FIST':
                lane = hand_lane(point)
                if lane is not None:
                    held_fists[label] = lane
                    if label in open_hands:
                        actions.append(('hold', lane, label))
                open_hands.pop(label, None)
            else:
                open_hands.pop(label, None)
        self.open_hands = open_hands
        self.last_seen = {label: stamp for label, stamp in self.last_seen.items() if label in open_hands}
        self.missing = set(open_hands) - seen
        return actions, held_fists
