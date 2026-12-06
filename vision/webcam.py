"""Capture webcam frames with MediaPipe hand tracking."""
from math import dist

import cv2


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

    @staticmethod
    def get_hand_state(hand_landmarks):
        points = [(point.x, point.y, point.z) for point in hand_landmarks.landmark]
        folded_count = 0
        for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
            base, middle, end = points[mcp], points[pip], points[tip]
            # A folded fingertip returns toward the base regardless of hand orientation.
            if dist(base, end) < 1.2 * dist(base, middle):
                folded_count += 1
        return "FIST" if folded_count >= 3 else "OPEN"

    def process(self, frame):
        frame = cv2.resize(cv2.flip(frame, 1), (640, 480))
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb_frame)

        hands_data = []
        if results.multi_hand_landmarks and results.multi_handedness:
            poses = results.multi_hand_world_landmarks or results.multi_hand_landmarks
            for hand_landmarks, handedness, pose in zip(
                results.multi_hand_landmarks, results.multi_handedness, poses
            ):
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                hand_label = handedness.classification[0].label
                h, w, _ = frame.shape
                palm = hand_landmarks.landmark[9]  # Middle-finger MCP
                cx, cy = int(palm.x * w), int(palm.y * h)

                hands_data.append({
                    "label": hand_label,
                    "center": (cx, cy),
                    "landmarks": [(int(p.x * w), int(p.y * h)) for p in hand_landmarks.landmark],
                    "shape": self.get_hand_state(pose)
                })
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
