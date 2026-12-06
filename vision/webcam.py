"""Capture webcam frames with MediaPipe hand tracking."""
from time import monotonic

import cv2

from vision.hand_shape import HandShapeFilter, evaluate_fist
from vision.hand_identity import HandIdentityTracker


class HandShapeTracker:
    def __init__(self):
        import mediapipe as mp

        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.7,
            min_tracking_confidence=0.7
        )
        self.mp_draw = mp.solutions.drawing_utils
        self.shape_filter = HandShapeFilter()
        self.identities = HandIdentityTracker()

    @staticmethod
    def get_hand_state(hand_landmarks):
        """Raw pose only; live frames use the temporal filter below."""
        return 'FIST' if evaluate_fist(hand_landmarks) else 'OPEN'

    def process(self, frame):
        frame = cv2.resize(cv2.flip(frame, 1), (640, 480))
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb_frame)
        stamp = monotonic()

        observations = []
        if results.multi_hand_landmarks and results.multi_handedness:
            poses = results.multi_hand_world_landmarks or results.multi_hand_landmarks
            for hand_landmarks, handedness, pose in zip(
                results.multi_hand_landmarks, results.multi_handedness, poses
            ):
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                classification = handedness.classification[0]
                h, w, _ = frame.shape
                palm = hand_landmarks.landmark[9]  # Middle-finger MCP
                cx, cy = int(palm.x * w), int(palm.y * h)

                observations.append({
                    "reported_label": classification.label,
                    "handedness_score": classification.score,
                    "center": (cx, cy),
                    "landmarks": [(int(p.x * w), int(p.y * h)) for p in hand_landmarks.landmark],
                    "pose": pose,
                })
        hands_data = self.identities.update(observations, stamp)
        for hand in hands_data:
            hand['shape'] = self.shape_filter.update(hand['label'], hand.pop('pose'),
                                                     hand['center'][1], stamp)
        self.shape_filter.expire(stamp)
        return frame, hands_data


tracker = None


def configure(camera):
    global tracker
    if not camera.isOpened():
        raise RuntimeError('Cannot open webcam. Try --keyboard or --camera 1.')

    if tracker is None:
        tracker = HandShapeTracker()


def close():
    global tracker
    if tracker is not None:
        active_tracker, tracker = tracker, None
        active_tracker.hands.close()


def read(camera):
    ok, frame = camera.read()
    if not ok or frame is None:
        return None, []
    return tracker.process(frame)
