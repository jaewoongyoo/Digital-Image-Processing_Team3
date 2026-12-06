"""Capture webcam frames with MediaPipe hand tracking."""
from time import monotonic
import sys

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

    def process(self, frame, *, annotate=True):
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
                if annotate:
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
scene = None


def configure(camera, *, ar=False):
    """Raw landmarks by default for diagnostics; the main game opts into AR."""
    global tracker, scene
    if not camera.isOpened():
        raise RuntimeError('Cannot open webcam. Try --keyboard or --camera 1.')

    if tracker is None:
        tracker = HandShapeTracker()
    if scene is not None:
        scene.close()
        scene = None
    if ar:
        from vision.ar_scene import ARCompositor

        try:
            scene = ARCompositor()
        except (ImportError, AttributeError, OSError, RuntimeError, cv2.error) as exc:
            print(f'Hand Beat AR disabled; using raw camera: {exc}', file=sys.stderr)


def close():
    global tracker, scene
    active_tracker, tracker = tracker, None
    active_scene, scene = scene, None
    try:
        if active_tracker is not None:
            active_tracker.hands.close()
    finally:
        if active_scene is not None:
            active_scene.close()


def read(camera):
    global scene
    ok, frame = camera.read()
    if not ok or frame is None:
        if scene is not None:
            scene.reset()
        return None, []
    frame, hands = tracker.process(frame, annotate=scene is None)
    if scene is not None:
        try:
            return scene.compose(frame, hands)
        except (RuntimeError, ValueError, cv2.error) as exc:
            print(f'Hand Beat AR disabled; using raw camera: {exc}', file=sys.stderr)
            failed_scene, scene = scene, None
            failed_scene.close()
    return frame, hands
