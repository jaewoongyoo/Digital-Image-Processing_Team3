"""Camera coordinates use a mirrored 640 x 480 frame."""
from settings import HIT_Y, RESET_Y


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
            if (self.ready and 0 < dt <= 0.15 and old_y < self.hit_y <= y
                    and (y - old_y) / dt >= self.min_speed):
                self.ready = False
                event = lane
        self.previous = (x, y, timestamp)
        return event


FIST_ZONE_TOP = 350


class FistDetector:
    def __init__(self):
        self.previous_shapes = {}

    def update(self, hands):
        hit_lanes = []
        held_lanes = set()
        current_shapes = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            current_shapes[label] = shape
            x, y = hand['center']
            if shape != 'FIST' or not FIST_ZONE_TOP <= y < 480:
                continue
            lane = min(3, max(0, x // 160))
            held_lanes.add(lane)
            if self.previous_shapes.get(label, 'OPEN') == 'OPEN' and lane not in hit_lanes:
                hit_lanes.append(lane)
        self.previous_shapes = current_shapes
        return hit_lanes, held_lanes
