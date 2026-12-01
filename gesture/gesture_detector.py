"""Camera coordinates use a mirrored 640 x 480 frame."""
from settings import FIST_ZONE_TOP, HIT_Y, PALM_HIT_SPEED, RESET_Y


class GestureDetector:
    def __init__(self, hit_y=HIT_Y, reset_y=RESET_Y, min_speed=180):
        self.hit_y, self.reset_y, self.min_speed = hit_y, reset_y, min_speed
        self.ready = False
        self.previous = None

    def update(self, point, timestamp, locked=False):
        if point is None or locked:
            self.previous = None
            self.ready = False
            return None
        x, y = point
        lane = min(3, max(0, int(x // 160)))
        if y < self.reset_y:
            self.ready = True
        event = None
        if self.previous is not None:
            _, old_y, old_t = self.previous
            dt = timestamp - old_t
            if self.ready and old_y < self.hit_y <= y:
                self.ready = False
                if 0 < dt <= 0.15 and (y - old_y) / dt >= self.min_speed:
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

    def update(self, hands, timestamp):
        actions = []
        open_hands = {}
        held_fists = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            point = hand['center']
            if shape == 'OPEN':
                strike = self.open_hands.get(label)
                if strike is None:
                    strike = GestureDetector(min_speed=PALM_HIT_SPEED)
                open_hands[label] = strike
                lane = strike.update(point, timestamp)
                if lane is not None and hand_lane(point) == lane:
                    actions.append(('tap', lane, label))
            elif shape == 'FIST':
                lane = hand_lane(point)
                if lane is not None:
                    held_fists[label] = lane
                    if label in self.open_hands:
                        actions.append(('hold', lane, label))
        self.open_hands = open_hands
        return actions, held_fists
