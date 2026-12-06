"""Capture webcam frames with MediaPipe hand tracking."""
import cv2

from vision.hand_shape import HandShapeFilter, evaluate_fist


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

    @staticmethod
    def get_hand_state(hand_landmarks):
        return 'FIST' if evaluate_fist(hand_landmarks) else 'OPEN'

    def process(self, frame):
        frame = cv2.resize(cv2.flip(frame, 1), (640, 480))
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb_frame)

        hands_data = []
        if results.multi_hand_landmarks and results.multi_handedness:
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                hand_label = handedness.classification[0].label
                h, w, _ = frame.shape
                palm = hand_landmarks.landmark[9]  # Middle-finger MCP
                cx, cy = int(palm.x * w), int(palm.y * h)

                hands_data.append({
                    "label": hand_label,
                    "center": (cx, cy),
                    "landmarks": [(int(p.x * w), int(p.y * h)) for p in hand_landmarks.landmark],
                    "shape": self.shape_filter.update(hand_label, hand_landmarks, cy)
                })
        self.shape_filter.retain({hand['label'] for hand in hands_data})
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
