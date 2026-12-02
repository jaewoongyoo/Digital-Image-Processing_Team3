"""Bare-hand pointer, separate from the team's existing color-marker tracker."""
import cv2


class HandPointer:
    def __init__(self):
        try:
            import mediapipe as mp
        except ImportError as exc:
            raise RuntimeError('Install hand tracking: python -m pip install -r requirements.txt') from exc
        self.hands = mp.solutions.hands.Hands(
            max_num_hands=1, model_complexity=0,
            min_detection_confidence=0.5, min_tracking_confidence=0.5)

    def locate(self, frame):
        result = self.hands.process(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
        if not result.multi_hand_landmarks:
            return None
        # Index fingertip is the same point used for rendering and panel input.
        tip = result.multi_hand_landmarks[0].landmark[8]
        height, width = frame.shape[:2]
        return (max(0, min(width - 1, int(tip.x * width))),
                max(0, min(height - 1, int(tip.y * height))))

    def close(self):
        self.hands.close()
