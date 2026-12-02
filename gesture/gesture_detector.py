"""Camera coordinates use a mirrored 640 x 480 frame."""
from settings import INPUT_ZONE_TOP

TAP_TRACKING_GRACE = 0.20


def hand_lane(center):
    x, y = center
    if 0 <= x < 640 and INPUT_ZONE_TOP <= y < 480:
        return x // 160
    return None


class HandMotionDetector:
    def __init__(self):
        self.open_hands = set()
        self.tap_positions = {}

    def update(self, hands, timestamp):
        actions = []
        open_hands = set()
        held_fists = {}
        tap_positions = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            lane = hand_lane(hand['center'])
            if shape == 'OPEN':
                open_hands.add(label)
            elif shape == 'FIST' and lane is not None:
                held_fists[label] = lane
                if label in self.open_hands:
                    actions.append(('hold', lane, label))

            previous_lane, _ = self.tap_positions.get(label, (None, timestamp))
            if lane is not None and lane != previous_lane:
                actions.append(('tap', lane, label))
            tap_positions[label] = (lane, timestamp)

        # A brief tracking dropout should not retrigger a stationary hand.
        for label, (lane, seen_at) in self.tap_positions.items():
            if label not in tap_positions and timestamp - seen_at <= TAP_TRACKING_GRACE:
                tap_positions[label] = (lane, seen_at)
        self.tap_positions = tap_positions
        self.open_hands = open_hands
        return actions, held_fists
