"""Main-game person matting over a procedural neon stage (no pose decisions)."""
from functools import lru_cache
from time import monotonic

import cv2
import numpy as np


@lru_cache(maxsize=1)
def neon_stage():
    yy, xx = np.mgrid[:480, :640].astype(np.float32)
    frame = np.full((480, 640, 3), (24, 12, 14), dtype=np.float32)
    for x, color in ((35, (95, 70, 8)), (605, (100, 25, 70))):
        light = np.exp(-((xx - x) / 180) ** 2 - ((yy - 280) / 280) ** 2)
        frame += light[..., None] * np.array(color, dtype=np.float32)
    frame = np.clip(frame, 0, 255).astype(np.uint8)
    for side in (0, 1):
        for offset in (0, 24, 48):
            x = 28 + offset if side == 0 else 612 - offset
            color = (160, 95, 18) if side == 0 else (160, 50, 125)
            cv2.line(frame, (x, 96 + offset), (x, 302 - offset), color, 1, cv2.LINE_AA)
            cv2.line(frame, (x, 96 + offset), (x + (22 if side == 0 else -22), 76 + offset),
                     color, 1, cv2.LINE_AA)
    for x in range(-320, 1000, 80):
        cv2.line(frame, (320 + (x - 320) // 4, 328), (x, 479), (65, 43, 43), 1, cv2.LINE_AA)
    for y in (340, 357, 383, 420, 472):
        cv2.line(frame, (0, y), (639, y), (65, 43, 43), 1, cv2.LINE_AA)
    frame.flags.writeable = False
    return frame


def hand_mask(hands):
    """Cover the real hand silhouette, including a small landmark error margin."""
    mask = np.zeros((480, 640), dtype=np.uint8)
    for hand in hands:
        points = hand.get('landmarks', ())
        if len(points) == 21:
            points = np.clip(np.asarray(points, dtype=np.int32), (-80, -80), (719, 559))
            cv2.fillConvexPoly(mask, cv2.convexHull(points), 255)
        else:
            cv2.circle(mask, tuple(map(int, hand['center'])), 25, 255, -1)
    return cv2.dilate(mask, np.ones((25, 25), dtype=np.uint8))


def composite_person(frame, probability, hands, *, removal=None):
    """Pure compositing; input pixels, landmarks and game state remain untouched."""
    probability = np.asarray(probability, dtype=np.float32)
    if probability.shape != frame.shape[:2] or not np.isfinite(probability).all():
        raise ValueError('Invalid person segmentation mask')
    alpha = np.clip((probability - .25) / .50, 0., 1.)
    alpha = cv2.GaussianBlur(alpha, (5, 5), 0)
    # Webcam upper-body framing: gently dissolve the lower torso into the stage.
    fade = np.clip((442 - np.arange(480, dtype=np.float32)) / 90, 0., 1.)
    alpha *= fade[:, None]
    removal = hand_mask(hands) if removal is None else removal
    alpha *= 1 - removal.astype(np.float32) / 255
    alpha = alpha[..., None]
    stage = neon_stage()
    result = np.clip(frame.astype(np.float32) * alpha + stage * (1 - alpha), 0, 255).astype(np.uint8)
    edge = cv2.morphologyEx((alpha[..., 0] * 255).astype(np.uint8), cv2.MORPH_GRADIENT,
                            np.ones((3, 3), np.uint8)).astype(np.float32) / 255
    result = np.clip(result.astype(np.float32) + edge[..., None] * (45, 30, 5), 0, 255).astype(np.uint8)
    return result, [dict(hand, avatar=True) for hand in hands]


class ARCompositor:
    def __init__(self):
        import mediapipe as mp

        self.segmenter = mp.solutions.selfie_segmentation.SelfieSegmentation(model_selection=1)
        self.removals = {}

    def compose(self, frame, hands):
        # The landscape model is designed for selfie/video-conference framing.
        small = cv2.resize(frame, (320, 240))
        prediction = self.segmenter.process(cv2.cvtColor(small, cv2.COLOR_BGR2RGB))
        if prediction.segmentation_mask is None:
            raise RuntimeError('Person segmentation returned no mask')
        probability = cv2.resize(prediction.segmentation_mask, (640, 480), interpolation=cv2.INTER_LINEAR)
        stamp = monotonic()
        self.removals = {label: entry for label, entry in self.removals.items() if stamp - entry[0] < .15}
        for hand in hands:
            self.removals[hand['label']] = (stamp, hand_mask([hand]))
        removal = np.zeros((480, 640), dtype=np.uint8)
        for _, mask in self.removals.values():
            np.maximum(removal, mask, out=removal)
        return composite_person(frame, probability, hands, removal=removal)

    def reset(self):
        self.removals.clear()

    def close(self):
        self.segmenter.close()
        self.reset()
