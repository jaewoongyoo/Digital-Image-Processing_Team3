"""Camera coordinates use a mirrored 640 x 480 frame."""
from settings import HIT_Y, RESET_Y


def panel_lane(point):
    """Map the visible pointer to a receptor in mirrored camera coordinates."""
    if point is None:
        return None
    x, y = point
    if not (0 <= x < 640 and HIT_Y - 17 <= y <= HIT_Y + 20):
        return None
    lane = int(x // 160)
    if lane * 160 + 12 <= x <= (lane + 1) * 160 - 12:
        return lane
    return None


class PointerInput:
    """One strike on panel entry; continuous occupancy sustains a hold."""
    def __init__(self):
        self.previous_lane = None

    def update(self, point):
        lane = panel_lane(point)
        entered = lane is not None and lane != self.previous_lane
        self.previous_lane = lane
        return lane if entered else None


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
