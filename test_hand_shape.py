import math
import threading
import time

import cv2
import mediapipe as mp
import numpy as np

# 게임과 같은 좌표를 쓰기 위해 settings.py에서 가져온다.
# (이 파일이 프로젝트 루트가 아닌 곳에서 실행되어 import가 실패하면 README 기준 기본값 사용)
try:
    from settings import FIST_ZONE_TOP, HIT_Y
except ImportError:
    HIT_Y, FIST_ZONE_TOP = 425, 350

FRAME_W, FRAME_H = 640, 480      # 카메라 캡처 & 화면 표시 해상도
INFER_W, INFER_H = 320, 240      # MediaPipe에 넣는 해상도 (landmark는 0~1 정규화라 좌표 계산엔 영향 없음)

# ---- 좌표 기반 HIT 판정 설정 (게임 화면 좌표와 동일) ----
LANE_COUNT = 4
LANE_W = FRAME_W // LANE_COUNT          # 160
PAD_TOP_Y = HIT_Y - 17                  # 패드 윗변: 손 중심이 이 아래로 들어오는 순간마다 HIT
                                        # (너무 낮게 느껴지면 HIT_Y - 60 처럼 올려서 조정)
HIT_HOLD_FRAMES = 5                     # HIT! 상태 유지 프레임 수
PAD_GLOW_SECONDS = 0.5                  # HIT 후 패드가 파랗게 켜져 있다가 꺼지는 시간


def lane_of(cx):
    return min(max(int(cx // LANE_W), 0), LANE_COUNT - 1)


class CameraStream:
    """카메라 읽기를 별도 스레드로 분리해서, 추론 중에도 다음 프레임을 미리 받아둔다."""

    def __init__(self, index=0):
        self.cap = cv2.VideoCapture(index, cv2.CAP_DSHOW)
        self.cap.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
        self.cap.set(cv2.CAP_PROP_FPS, 30)
        self.cap.set(cv2.CAP_PROP_BUFFERSIZE, 1)

        self.lock = threading.Lock()
        self.new_frame = threading.Event()
        self.frame = None
        self.stopped = False
        self.thread = threading.Thread(target=self._loop, daemon=True)

    def isOpened(self):
        return self.cap.isOpened()

    def start(self):
        self.thread.start()
        return self

    def _loop(self):
        while not self.stopped:
            ok, frame = self.cap.read()
            if ok:
                with self.lock:
                    self.frame = frame
                    self.new_frame.set()

    def read(self, timeout=0.05):
        """새 프레임이 올 때까지 잠깐 대기(CPU 낭비 없음). 없으면 None (같은 프레임 중복 처리 방지)."""
        if not self.new_frame.wait(timeout):
            return None
        with self.lock:
            frame, self.frame = self.frame, None
            self.new_frame.clear()
        return frame

    def release(self):
        self.stopped = True
        self.thread.join(timeout=1)
        self.cap.release()


class HandShapeTracker:
    def __init__(self):
        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            model_complexity=0,
            min_detection_confidence=0.65,
            min_tracking_confidence=0.65,
        )
        self.mp_draw = mp.solutions.drawing_utils

        self.confirmed_shape = {"Left": "OPEN", "Right": "OPEN"}
        self.release_streak = {"Left": 0, "Right": 0}
        self.hit_timer = {"Left": 0, "Right": 0}
        self.hit_lane = {"Left": None, "Right": None}
        # 손이 현재 들어가 있는 패드 레인 (패드 밖이면 None). 새 패드에 들어올 때마다 HIT 발생
        self.pad_lane = {"Left": None, "Right": None}

    def _evaluate_fist(self, hand_landmarks, is_already_fist):
        finger_joints = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))

        lm = hand_landmarks.landmark
        wrist = lm[0]
        mid_base = lm[9]
        hand_size = max(math.hypot(mid_base.x - wrist.x, mid_base.y - wrist.y), 1e-6)

        ratio_mcp_th = 1.85 if is_already_fist else 1.48
        ratio_base_th = 1.25 if is_already_fist else 0.98
        ratio_wrist_th = 1.55 if is_already_fist else 1.30
        required_fingers = 2 if is_already_fist else 3

        folded_count = 0
        for mcp, pip, tip in finger_joints:
            p_mcp, p_pip, p_tip = lm[mcp], lm[pip], lm[tip]

            dist_tip_mcp = math.hypot(p_tip.x - p_mcp.x, p_tip.y - p_mcp.y)
            dist_pip_mcp = max(math.hypot(p_pip.x - p_mcp.x, p_pip.y - p_mcp.y), 1e-6)
            dist_tip_base = math.hypot(p_tip.x - mid_base.x, p_tip.y - mid_base.y)
            dist_tip_wrist = math.hypot(p_tip.x - wrist.x, p_tip.y - wrist.y)

            ratio_mcp = dist_tip_mcp / dist_pip_mcp
            ratio_base = dist_tip_base / hand_size
            ratio_wrist = dist_tip_wrist / hand_size

            if ratio_mcp < ratio_mcp_th or (ratio_base < ratio_base_th and ratio_wrist < ratio_wrist_th):
                folded_count += 1
                if folded_count >= required_fingers:
                    return True

        return False

    def update_shape(self, label, hand_landmarks, dy):
        currently_fist = self.confirmed_shape[label] == "FIST"
        detected_fist = self._evaluate_fist(hand_landmarks, currently_fist)

        # 빠르게 내려오는 순간 관절 겹침으로 인한 순간 FIST 진입 차단
        if not currently_fist and detected_fist and dy > 6:
            detected_fist = False

        if not currently_fist:
            if detected_fist:
                self.confirmed_shape[label] = "FIST"
                self.release_streak[label] = 0
        else:
            if not detected_fist:
                self.release_streak[label] += 1
                if self.release_streak[label] >= 4:
                    self.confirmed_shape[label] = "OPEN"
                    self.release_streak[label] = 0
            else:
                self.release_streak[label] = 0

        return self.confirmed_shape[label]

    def _reset_hand(self, label, prev_y_dict):
        prev_y_dict[label] = FRAME_H // 2
        self.confirmed_shape[label] = "OPEN"
        self.release_streak[label] = 0
        self.hit_timer[label] = 0
        self.hit_lane[label] = None
        self.pad_lane[label] = None

    def process(self, frame, prev_y_dict, draw=True):
        frame = cv2.flip(frame, 1)
        if frame.shape[1] != FRAME_W or frame.shape[0] != FRAME_H:
            frame = cv2.resize(frame, (FRAME_W, FRAME_H))

        small = cv2.resize(frame, (INFER_W, INFER_H), interpolation=cv2.INTER_LINEAR)
        rgb = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        rgb.flags.writeable = False
        results = self.hands.process(rgb)

        hands_data = []
        current_labels = []

        if results.multi_hand_landmarks and results.multi_handedness:
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                label = handedness.classification[0].label
                if label in current_labels:
                    continue  # 같은 라벨이 두 번 잡히면 상태가 꼬이므로 건너뜀
                current_labels.append(label)

                if draw:
                    self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                palm = hand_landmarks.landmark[9]
                cx = int(palm.x * FRAME_W)
                cy = int(palm.y * FRAME_H)

                dy = cy - prev_y_dict.get(label, cy)
                shape = self.update_shape(label, hand_landmarks, dy)

                lane = lane_of(cx)
                in_pad = cy >= PAD_TOP_Y
                in_hold_zone = cy >= FIST_ZONE_TOP

                # HIT 유지 타이머 감소
                if self.hit_timer[label] > 0:
                    self.hit_timer[label] -= 1
                    if self.hit_timer[label] == 0:
                        self.hit_lane[label] = None

                # 패드 밖으로 나가면 다음에 들어올 때 다시 HIT 가능 (라인을 넘을 필요 없음)
                if not in_pad:
                    self.pad_lane[label] = None

                hit_event = False
                if shape == "FIST":
                    self.hit_timer[label] = 0
                    self.hit_lane[label] = None
                    if in_pad:
                        self.pad_lane[label] = lane  # 주먹으로 패드에 있다가 펴도 HIT로 안 치게 함
                    action = "HOLD (FIST)"
                else:
                    # HIT 트리거: OPEN 상태 + 패드에 새로 진입 (다른 레인 패드로 옮겨가도 발생)
                    if in_pad and self.pad_lane[label] != lane:
                        self.pad_lane[label] = lane
                        self.hit_timer[label] = HIT_HOLD_FRAMES
                        self.hit_lane[label] = lane
                        hit_event = True
                    action = "HIT!" if self.hit_timer[label] > 0 else "NONE"

                prev_y_dict[label] = cy
                hands_data.append({
                    "label": label,
                    "center": (cx, cy),
                    "shape": shape,
                    "action": action,
                    "dy": dy,
                    "lane": lane,                          # 현재 손이 있는 레인 (0~3)
                    "in_pad": in_pad,                      # 패드 영역 안에 있는지
                    "in_hold_zone": in_hold_zone,          # HOLD 영역(FIST_ZONE_TOP 아래) 안에 있는지
                    "hit_event": hit_event,                # HIT가 '이번 프레임에' 발생했는지
                    "hit_lane": self.hit_lane[label],      # HIT!일 때 맞힌 레인 (아니면 None)
                })

        for lbl in ("Left", "Right"):
            if lbl not in current_labels:
                self._reset_hand(lbl, prev_y_dict)

        return frame, hands_data


# ---------------------------------------------------------------------------
# 화면 출력 (게임 interface 쪽 패드 그리기와 동일한 모양/색)
# ---------------------------------------------------------------------------
class PadEffects:
    """HIT가 들어온 레인을 PAD_GLOW_SECONDS 동안 파랗게 밝혔다가 서서히 끈다."""

    def __init__(self):
        self.strikes = [-float('inf')] * LANE_COUNT

    def trigger(self, lane, timestamp):
        self.strikes[lane] = timestamp

    def strengths(self, timestamp, held_lanes=()):
        return [max(1.0 if lane in held_lanes else 0.0,
                    max(0.0, 1.0 - (timestamp - strike) / PAD_GLOW_SECONDS))
                for lane, strike in enumerate(self.strikes)]


def rounded_rect(frame, left, top, right, bottom, radius, color):
    cv2.rectangle(frame, (left + radius, top), (right - radius, bottom), color, -1)
    cv2.rectangle(frame, (left, top + radius), (right, bottom - radius), color, -1)
    for x in (left + radius, right - radius):
        for y in (top + radius, bottom - radius):
            cv2.circle(frame, (x, y), radius, color, -1, cv2.LINE_AA)


class PadRenderer:
    """패드의 고정된 그림을 처음에 한 번만 그려 두고, 매 프레임에는 복사만 한다.

    - 꺼진 상태의 패드: 미리 그려 둔 이미지를 마스크로 복사 (도형 수십 개를 매 프레임 다시 그리지 않음)
    - 켜진 레인: 해당 레인의 밝은 표면만 추가로 그림
    - 글로우: 켜진 레인이 있을 때만, 패드 주변의 좁은 영역에서만 블러 처리 (전체 화면 블러 제거)
    """

    def __init__(self):
        self.y0 = max(0, HIT_Y - 18)
        self.y1 = min(FRAME_H, HIT_Y + 30)
        # GaussianBlur(sigma=9)가 번지는 범위(약 27px)보다 여유를 둔 글로우 작업 영역
        self.gy0 = max(0, HIT_Y - 65 - 28)
        self.gy1 = min(FRAME_H, HIT_Y + 22 + 28)
        self.glow_buf = np.zeros((self.gy1 - self.gy0, FRAME_W, 3), np.uint8)

        layer = np.zeros((FRAME_H, FRAME_W, 3), np.uint8)
        mask = np.zeros((FRAME_H, FRAME_W), np.uint8)
        for lane in range(LANE_COUNT):
            left, right = self._bounds(lane)
            rounded_rect(mask, left - 3, HIT_Y - 12, right + 3, HIT_Y + 28, 16, 255)
            rounded_rect(mask, left, HIT_Y - 17, right, HIT_Y + 20, 16, 255)
            self._draw_pad(layer, left, right)
        self.layer = layer[self.y0:self.y1].copy()
        self.mask = (mask[self.y0:self.y1] >= 128)[:, :, None]

    @staticmethod
    def _bounds(lane):
        return lane * LANE_W + 12, (lane + 1) * LANE_W - 12

    @staticmethod
    def _draw_pad(img, left, right):
        rounded_rect(img, left - 3, HIT_Y - 12, right + 3, HIT_Y + 28, 16, (12, 13, 16))
        rounded_rect(img, left, HIT_Y - 17, right, HIT_Y + 20, 16, (105, 110, 114))
        rounded_rect(img, left + 2, HIT_Y - 16, right - 2, HIT_Y + 15, 14, (185, 193, 196))
        rounded_rect(img, left + 4, HIT_Y - 15, right - 4, HIT_Y + 10, 12, (21, 24, 27))
        rounded_rect(img, left + 8, HIT_Y - 13, right - 8, HIT_Y + 5, 9, (185, 210, 55))
        rounded_rect(img, left + 9, HIT_Y - 12, right - 9, HIT_Y + 4, 8, (36, 39, 42))  # 꺼진 표면
        cv2.line(img, (left + 20, HIT_Y + 14), (right - 20, HIT_Y + 14), (220, 225, 225), 1, cv2.LINE_AA)

    def draw(self, frame, strengths):
        lit = [(lane, s) for lane, s in enumerate(strengths) if s > 0.02]

        if lit:  # 파란 글로우: 켜진 레인이 있을 때만, 좁은 영역에서만 계산
            glow = self.glow_buf
            glow[:] = 0
            cy = HIT_Y - self.gy0
            for lane, s in lit:
                x = lane * LANE_W + LANE_W // 2
                cv2.ellipse(glow, (x, cy), (65, 22), 0, 0, 360,
                            tuple(int(c * s) for c in (200, 150, 35)), -1, cv2.LINE_AA)  # BGR: 파란색 계열
                cv2.rectangle(glow, (x - 48, cy - 65), (x + 48, cy),
                              tuple(int(c * s) for c in (45, 30, 5)), -1)
            roi = frame[self.gy0:self.gy1]
            roi[:] = cv2.add(roi, cv2.GaussianBlur(glow, (0, 0), 9))

        # 꺼진 패드 전체를 한 번에 복사
        np.copyto(frame[self.y0:self.y1], self.layer, where=self.mask)

        # 켜진 레인만 밝은 표면을 위에 덧그림
        for lane, s in lit:
            left, right = self._bounds(lane)
            color = tuple(int(a + (b - a) * s) for a, b in zip((36, 39, 42), (245, 235, 130)))
            rounded_rect(frame, left + 9, HIT_Y - 12, right - 9, HIT_Y + 4, 8, color)
            cv2.line(frame, (left + 20, HIT_Y - 8), (right - 20, HIT_Y - 8),
                     tuple(int(c * s) for c in (255, 255, 235)), 2, cv2.LINE_AA)


class PadEffects:
    """HIT가 들어온 레인을 PAD_GLOW_SECONDS 동안 파랗게 밝혔다가 서서히 끈다."""

    def __init__(self):
        self.strikes = [-float('inf')] * LANE_COUNT

    def trigger(self, lane, timestamp):
        self.strikes[lane] = timestamp

    def strengths(self, timestamp, held_lanes=()):
        return [max(1.0 if lane in held_lanes else 0.0,
                    max(0.0, 1.0 - (timestamp - strike) / PAD_GLOW_SECONDS))
                for lane, strike in enumerate(self.strikes)]


def draw_zones(frame, renderer, strengths):
    """게임과 같은 레인 구분선, HOLD 영역 선, 패드를 그린다."""
    for i in range(1, LANE_COUNT):
        cv2.line(frame, (i * LANE_W, 90), (i * LANE_W, FRAME_H), (95, 95, 95), 1)

    cv2.line(frame, (0, FIST_ZONE_TOP), (FRAME_W - 1, FIST_ZONE_TOP), (155, 165, 175), 1)
    cv2.putText(frame, "HOLD zone", (527, FIST_ZONE_TOP + 16),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (210, 210, 210), 1, cv2.LINE_AA)

    renderer.draw(frame, strengths)


def main():
    cam = CameraStream(0)
    if not cam.isOpened():
        raise RuntimeError("Cannot open webcam.")
    cam.start()

    tracker = HandShapeTracker()
    effects = PadEffects()
    renderer = PadRenderer()
    prev_y_dict = {"Left": FRAME_H // 2, "Right": FRAME_H // 2}
    draw_landmarks = False      # 'L' 키로 켜고 끔 (랜드마크 그리기는 꽤 무거움)

    frames = 0
    infer_sum = draw_sum = 0.0
    stat_text = "FPS: --"
    t_fps = time.perf_counter()

    try:
        while True:
            frame = cam.read()
            if frame is None:
                if cv2.waitKey(1) & 0xFF == 27:
                    break
                continue

            t0 = time.perf_counter()
            frame, hands_data = tracker.process(frame, prev_y_dict, draw=draw_landmarks)
            t1 = time.perf_counter()

            now_t = time.monotonic()
            held_lanes = set()
            for hand in hands_data:
                if hand["hit_event"]:
                    effects.trigger(hand["hit_lane"], now_t)      # HIT 순간 패드가 파랗게 켜짐
                if hand["shape"] == "FIST" and hand["in_hold_zone"]:
                    held_lanes.add(hand["lane"])                   # HOLD 중에는 계속 켜짐

            draw_zones(frame, renderer, effects.strengths(now_t, held_lanes))

            for hand in hands_data:
                cx, cy = hand["center"]
                action = hand["action"]
                color = (0, 255, 0) if action == "HIT!" else (
                    (0, 0, 255) if "HOLD" in action else (255, 255, 255)
                )
                cv2.circle(frame, (cx, cy), 16, color, 2)
                cv2.circle(frame, (cx, cy), 8, (255, 255, 255), -1)
                cv2.putText(frame, f"{hand['label']}: {action}", (cx - 50, cy - 24),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            t2 = time.perf_counter()
            infer_sum += (t1 - t0) * 1000
            draw_sum += (t2 - t1) * 1000
            frames += 1
            if t2 - t_fps >= 1.0:
                stat_text = (f"FPS: {frames / (t2 - t_fps):.1f}  infer: {infer_sum / frames:.1f} ms"
                             f"  draw: {draw_sum / frames:.1f} ms")
                frames, infer_sum, draw_sum, t_fps = 0, 0.0, 0.0, t2
            cv2.putText(frame, stat_text, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            cv2.imshow("Hand Beat - Motion Test", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27:
                break
            if key in (ord("l"), ord("L")):
                draw_landmarks = not draw_landmarks
    finally:
        cam.release()
        tracker.hands.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()