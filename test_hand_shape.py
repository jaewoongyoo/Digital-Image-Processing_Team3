import cv2
import mediapipe as mp
import math


class HandShapeTracker:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            min_detection_confidence=0.65,
            min_tracking_confidence=0.65
        )
        self.mp_draw = mp.solutions.drawing_utils

        self.confirmed_shape = {"Left": "OPEN", "Right": "OPEN"}
        self.release_streak = {"Left": 0, "Right": 0}
        self.hit_timer = {"Left": 0, "Right": 0}
        self.hit_cooldown = {"Left": 0, "Right": 0}

    def _evaluate_fist(self, hand_landmarks, is_already_fist):
        """
        진입(is_already_fist=False)은 엄격하게,
        유지(is_already_fist=True)는 각도가 틀어져도 안 풀리게 느슨하게 판정 (히스테리시스)
        """
        finger_joints = [
            [5, 6, 8],    # 검지
            [9, 10, 12],  # 중지
            [13, 14, 16], # 약지
            [17, 18, 20]  # 새끼
        ]

        wrist = hand_landmarks.landmark[0]
        mid_base = hand_landmarks.landmark[9]
        hand_size = max(math.hypot(mid_base.x - wrist.x, mid_base.y - wrist.y), 1e-6)

        # 이미 주먹 상태라면 유지 임계값을 크게 완화해서 각도 변화로 풀리는 현상 방지
        ratio_mcp_th = 1.85 if is_already_fist else 1.48
        ratio_base_th = 1.25 if is_already_fist else 0.98
        ratio_wrist_th = 1.55 if is_already_fist else 1.30
        required_fingers = 2 if is_already_fist else 3

        folded_count = 0
        for mcp, pip, tip in finger_joints:
            p_mcp = hand_landmarks.landmark[mcp]
            p_pip = hand_landmarks.landmark[pip]
            p_tip = hand_landmarks.landmark[tip]

            dist_tip_mcp = math.hypot(p_tip.x - p_mcp.x, p_tip.y - p_mcp.y)
            dist_pip_mcp = max(math.hypot(p_pip.x - p_mcp.x, p_pip.y - p_mcp.y), 1e-6)
            dist_tip_base = math.hypot(p_tip.x - mid_base.x, p_tip.y - mid_base.y)
            dist_tip_wrist = math.hypot(p_tip.x - wrist.x, p_tip.y - wrist.y)

            ratio_mcp = dist_tip_mcp / dist_pip_mcp
            ratio_base = dist_tip_base / hand_size
            ratio_wrist = dist_tip_wrist / hand_size

            if (ratio_mcp < ratio_mcp_th) or (ratio_base < ratio_base_th and ratio_wrist < ratio_wrist_th):
                folded_count += 1

        return folded_count >= required_fingers

    def update_shape(self, label, hand_landmarks, dy):
        currently_fist = self.confirmed_shape[label] == "FIST"
        detected_fist = self._evaluate_fist(hand_landmarks, currently_fist)

        # 손을 빠르게 내리는 순간(dy > 6) 관절 겹침으로 인한 순간 FIST 진입 차단
        if not currently_fist and detected_fist and dy > 6:
            detected_fist = False

        if not currently_fist:
            if detected_fist:
                self.confirmed_shape[label] = "FIST"
                self.release_streak[label] = 0
        else:
            # 이미 FIST 유지 중일 때는 연속 4프레임 이상 확실히 펴져야만 해제
            if not detected_fist:
                self.release_streak[label] += 1
                if self.release_streak[label] >= 4:
                    self.confirmed_shape[label] = "OPEN"
                    self.release_streak[label] = 0
            else:
                self.release_streak[label] = 0

        return self.confirmed_shape[label]

    def process(self, frame, prev_y_dict):
        frame = cv2.resize(cv2.flip(frame, 1), (640, 480))
        rgb_frame = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
        results = self.hands.process(rgb_frame)

        hands_data = []
        current_labels = []

        if results.multi_hand_landmarks and results.multi_handedness:
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                hand_label = handedness.classification[0].label
                current_labels.append(hand_label)

                h, w, _ = frame.shape
                cx = int(hand_landmarks.landmark[9].x * w)
                cy = int(hand_landmarks.landmark[9].y * h)

                prev_y = prev_y_dict.get(hand_label, cy)
                dy = cy - prev_y

                shape = self.update_shape(hand_label, hand_landmarks, dy)

                if self.hit_cooldown[hand_label] > 0:
                    self.hit_cooldown[hand_label] -= 1
                if self.hit_timer[hand_label] > 0:
                    self.hit_timer[hand_label] -= 1

                # HIT 트리거: OPEN 상태에서 아래로 내릴 때 발동 + 5프레임 동안 HIT 상태 유지
                if shape == "OPEN" and dy > 7 and self.hit_cooldown[hand_label] == 0:
                    self.hit_timer[hand_label] = 5
                    self.hit_cooldown[hand_label] = 6

                if shape == "FIST":
                    self.hit_timer[hand_label] = 0
                    action = "HOLD (FIST)"
                elif self.hit_timer[hand_label] > 0:
                    action = "HIT!"
                else:
                    action = "NONE"

                prev_y_dict[hand_label] = cy

                hands_data.append({
                    "label": hand_label,
                    "center": (cx, cy),
                    "shape": shape,
                    "action": action,
                    "dy": dy
                })

        for lbl in ["Left", "Right"]:
            if lbl not in current_labels:
                prev_y_dict[lbl] = 240
                self.confirmed_shape[lbl] = "OPEN"
                self.release_streak[lbl] = 0
                self.hit_timer[lbl] = 0
                self.hit_cooldown[lbl] = 0

        return frame, hands_data


def main():
    cap = cv2.VideoCapture(0)
    tracker = HandShapeTracker()
    prev_y_dict = {"Left": 240, "Right": 240}

    while True:
        ret, frame = cap.read()
        if not ret:
            break

        processed_frame, hands_data = tracker.process(frame, prev_y_dict)

        for hand in hands_data:
            cx, cy = hand["center"]
            label = hand["label"]
            action = hand["action"]

            color = (0, 255, 0) if action == "HIT!" else (
                (0, 0, 255) if "HOLD" in action else (255, 255, 255)
            )
            cv2.circle(processed_frame, (cx, cy), 16, color, 2)
            cv2.circle(processed_frame, (cx, cy), 8, (255, 255, 255), -1)
            cv2.putText(
                processed_frame,
                f"{label}: {action}",
                (cx - 50, cy - 24),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.7,
                color,
                2
            )

        cv2.imshow("Hand Beat - Motion Test", processed_frame)
        if cv2.waitKey(1) & 0xFF == 27:
            break

    cap.release()
    cv2.destroyAllWindows()


if __name__ == "__main__":
    main()