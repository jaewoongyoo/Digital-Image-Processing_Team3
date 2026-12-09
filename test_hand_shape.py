import math
import threading
import time
from collections import deque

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
# HIT 기준선: 손바닥의 '가장 아래 점'이 이 선을 넘으면 HIT. 버튼 그림(HIT_Y)보다 위에 둔다.
# 손이 카메라 맨 아래까지 내려가기 전에 판정하기 위함 (더 일찍 치고 싶으면 값을 줄이고, 늦추려면 키움)
HIT_TRIGGER_Y = HIT_Y - 85
REARM_MARGIN = 40                       # 기준선보다 이만큼 위로 올라가야 같은 레인을 다시 칠 수 있음
FAST_VY = 600                           # px/s 이상으로 빠르게 내려오면 '곧 넘을 것'으로 보고 미리 판정
LOOKAHEAD_SEC = 0.07                    # 빠르게 내려올 때 이 시간 뒤의 위치까지 예측해서 판정
LOST_VY = 400                           # 빠르게 내려오다 인식이 끊기면(카메라 밖으로 나가면) HIT로 인정할 최소 속도
LOST_MIN_Y = HIT_TRIGGER_Y - 100        # ...그리고 끊기기 직전 위치가 최소한 이 선보다 아래여야 함
HIT_MIN_INTERVAL = 0.2                  # 같은 손의 HIT 사이 최소 간격(초): 중복 판정 방지
PALM_POINTS = (0, 5, 9, 13, 17)         # 손목 + 손가락 뿌리: 손바닥의 가장 아래 점을 찾는 데 사용
HIT_HOLD_FRAMES = 5                     # HIT! 상태 유지 프레임 수
PAD_GLOW_SECONDS = 0.5                  # HIT 후 패드가 파랗게 켜져 있다가 꺼지는 시간

# ---- 시작(메뉴) 제스처 설정 (모두 '시간' 기준이라 fps와 무관) ----
HAND_LABELS = ("Left", "Right")
MENU_ITEMS = ("START", "CALIBRATE", "QUIT")
SWIPE_WINDOW = 0.35                     # 이 시간 안에서 '가장 왼쪽/오른쪽 지점 -> 지금'의 이동으로 쓸기를 판정
SWIPE_MIN_PX = 75                       # 쓸기로 인정할 최소 가로 이동량(640px 화면 기준)  (예전 100)
SWIPE_MIN_SPEED = 320                   # px/s: 이 속도 이상으로 움직여야 쓸기  (예전 450)
SWIPE_MAX_DRIFT = 0.8                   # (세로 이동 / 가로 이동) 상한. 너무 비스듬하면 무시  (예전 0.6)
SWIPE_COOLDOWN = 0.35                   # 같은 방향으로 연속 쓸기 사이 최소 간격
SWIPE_REARM_SPEED = 180                 # 쓸고 난 뒤 가로 속도가 이 값 아래로 떨어져야(손이 멈춰야) 다시 쓸 수 있음
SWIPE_REARM_TIMEOUT = 0.25              # ...멈추지 않아도 쿨다운 후 이 시간이 지나면 다시 쓸 수 있음 (연속 이동용)
SWIPE_RETURN_BLOCK = 0.7                # 쓸고 나서 이 시간 동안은 '반대 방향' 쓸기를 완전히 무시 (손이 제자리로 돌아오는 동작)
SWIPE_RETURN_STRICT = 1.6               # 이 시간(초)까지는 반대 방향이 더 크고 빠를 때만 인정
SWIPE_RETURN_FACTOR = 1.6               # ...그때 요구하는 거리/속도 배수 (의도한 반대 방향 쓸기는 더 크게 휘두르면 됨)
SWIPE_FIST_BLOCK = 0.25                 # 주먹이 이 시간 이상 유지되면 쓸기 무시 (빠르게 움직일 때 모양이 잠깐 주먹으로 튀는 건 허용)
ENABLE_OPEN_SWIPE = True                # 펼친 손 쓸기 사용 여부 (오입력이 많으면 False로 두고 엄지 제스처만 사용)
THUMB_HOLD_SEC = 0.4                    # 엄지를 한 방향으로 이만큼 유지하면 LEFT/RIGHT 이동
THUMB_REPEAT_SEC = 0.7                  # 계속 유지하면 이 간격으로 반복 이동
THUMB_GRACE = 0.15                      # 인식이 이 시간(초) 이내로 잠깐 끊기는 건 무시
THUMB_FOLD_FINGERS = 2                  # 엄지 제스처에서 접혀 있어야 하는 손가락 수 (검지~새끼, 느슨한 비율 기준). 0이면 손 모양과 무관하게 엄지가 옆으로 나오면 인정 (펼친 손 오입력 주의)
THUMB_MIN_LEN = 0.55                    # 엄지 길이(손목~가운데손가락 뿌리 거리 대비)가 이 값 이상이어야 '폈다'고 인정. 실행 중 키로 조절: U(+) / J(-)
THUMB_NEAR_MIN = 0.45                   # 엄지 끝이 검지 뿌리에서 이만큼(손 크기 대비) 이상 떨어져야 함
THUMB_OUTSIDE = 0.05                    # 엄지 끝이 손가락 뿌리 4개가 이루는 폭 '바깥'으로 손 크기의 이만큼 이상 나와야 인정 (접힌 엄지는 주먹 위/안쪽에 있음). 0이면 검사 안 함. 실행 중 키로 조절: I(+) / K(-)
THUMB_SIMPLE_MODE = True                # True: 주먹 상태에서 '엄지가 옆으로 펴져 있으면' 엄지가 가리키는 방향만으로 LEFT/RIGHT 판정 (손가락 접힘/손등 여부는 보지 않음).
                                        # (펼친 손의 엄지도 옆으로 벌어지므로 손을 펴고 가만히 있어도 이동이 튀면 False로 돌려 손가락 접힘 조건을 사용)
THUMB_STICKY = 0.25                     # 엄지가 한 번 감지되면 이 시간(초) 동안은 인식이 끊겨도 FIST 판정을 내지 않음 (엄지 우선)
THUMB_ALLOW_INWARD = True               # 엄지를 손바닥 쪽(안쪽)으로 가로질러 펴는 방향도 인정할지. 같은 손으로 LEFT/RIGHT 둘 다 쓰려면 True
THUMB_INWARD_MIN_LEN = 0.85             # 안쪽 방향은 평범한 주먹의 접힌 엄지와 헷갈리지 않게 이만큼 길게 펴야 함 (낮출수록 쉽지만 일반 주먹 오인식 위험)
THUMB_MAX_ANGLE = 75                    # 엄지가 수평에서 위/아래로 이 각도(도)까지 기울어도 '옆'으로 인정. 이보다 더 수직이면(엄지 척/아래) 방향 없음. 방향은 왼쪽/오른쪽 둘 중 하나로만 나옴
THUMB_SELECT_BLOCK = 0.8                # 엄지 제스처 직후(손이 주먹으로 돌아가는 동안)에는 이 시간 동안 '선택'을 세지 않음 (이동하다 실수로 선택되는 것 방지)
FIST_SELECT_SEC = 1.0                   # 주먹을 이 시간 동안 유지하면 '선택'
THUMB_BACK_SEC = 0.8                    # 주먹에서 엄지를 아래로 향하고 이 시간 유지하면 '뒤로' (CALIBRATE 화면에서만)
THUMB_DOWN_ANGLE = 60                   # 엄지가 수평에서 이 각도(도) 이상 아래로 향하면 '엄지 아래' (엄지 척=위쪽은 해당 없음)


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
        self.frame_ts = 0.0
        self.last_frame_time = time.perf_counter()   # read()로 받은 프레임의 촬영 시각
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
                    self.frame_ts = time.perf_counter()
                    self.new_frame.set()

    def read(self, timeout=0.05):
        """새 프레임이 올 때까지 잠깐 대기(CPU 낭비 없음). 없으면 None (같은 프레임 중복 처리 방지)."""
        if not self.new_frame.wait(timeout):
            return None
        with self.lock:
            frame, self.frame = self.frame, None
            self.last_frame_time = self.frame_ts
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
        self.prev_ref = {"Left": None, "Right": None}          # (시각, 손바닥 최하단 y)
        self.vy = {"Left": 0.0, "Right": 0.0}                  # 손바닥 최하단의 아래 방향 속도(px/s)
        self.last_hit_time = {"Left": -1e9, "Right": -1e9}
        self.last_seen = {"Left": None, "Right": None}         # 직전 프레임의 손 정보 (인식이 끊길 때 사용)
        self.thumb_reason = "-"
        self.thumb_until = {"Left": -1e9, "Right": -1e9}       # 이 시각까지는 엄지가 나와 있는 것으로 봄 (FIST보다 우선)

    def _evaluate_fist(self, hand_landmarks, is_already_fist, required=None):
        finger_joints = ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20))

        lm = hand_landmarks.landmark
        wrist = lm[0]
        mid_base = lm[9]
        hand_size = max(math.hypot(mid_base.x - wrist.x, mid_base.y - wrist.y), 1e-6)

        ratio_mcp_th = 1.85 if is_already_fist else 1.48
        ratio_base_th = 1.25 if is_already_fist else 0.98
        ratio_wrist_th = 1.55 if is_already_fist else 1.30
        required_fingers = required if required is not None else (2 if is_already_fist else 3)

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

    def count_folded(self, hand_landmarks):
        """접힌 손가락 수(검지~새끼, 느슨한 '유지' 기준)."""
        lm = hand_landmarks.landmark
        wrist, mid_base = lm[0], lm[9]
        hand_size = max(math.hypot(mid_base.x - wrist.x, mid_base.y - wrist.y), 1e-6)
        count = 0
        for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
            p_mcp, p_pip, p_tip = lm[mcp], lm[pip], lm[tip]
            ratio_mcp = math.hypot(p_tip.x - p_mcp.x, p_tip.y - p_mcp.y) / max(
                math.hypot(p_pip.x - p_mcp.x, p_pip.y - p_mcp.y), 1e-6)
            ratio_base = math.hypot(p_tip.x - mid_base.x, p_tip.y - mid_base.y) / hand_size
            ratio_wrist = math.hypot(p_tip.x - wrist.x, p_tip.y - wrist.y) / hand_size
            if ratio_mcp < 1.85 or (ratio_base < 1.25 and ratio_wrist < 1.55):
                count += 1
        return count

    def thumb_direction(self, hand_landmarks):
        """엄지를 옆으로 편 주먹 모양이면 'LEFT'/'RIGHT', 아니면 None (화면 기준: 거울 화면에서 보이는 방향).
        안 잡힐 때 이유는 self.thumb_reason에 남는다 (화면 디버그용).
        - 나머지 네 손가락이 접혀 있어야 하고(THUMB_FOLD_FINGERS개 이상, 느슨한 기준)
        - 엄지가 충분히 펴져 있어야 하며
        - 엄지가 위/아래가 아니라 옆을 향해야 한다. 손바닥/손등 어느 쪽을 보여도 같은 방식으로 판정한다."""
        lm = hand_landmarks.landmark
        folded = self.count_folded(hand_landmarks)
        hand_size = max(math.hypot((lm[9].x - lm[0].x) * FRAME_W, (lm[9].y - lm[0].y) * FRAME_H), 1e-6)
        dx = (lm[4].x - lm[2].x) * FRAME_W
        dy = (lm[4].y - lm[2].y) * FRAME_H
        length = math.hypot(dx, dy)
        angle = math.degrees(math.atan2(abs(dy), max(abs(dx), 1e-6)))   # 수평에서 기울어진 각도
        sideways = angle <= THUMB_MAX_ANGLE
        info = f"fold {folded} len {length / hand_size:.2f} angle {angle:.0f}/{THUMB_MAX_ANGLE}"

        if THUMB_SIMPLE_MODE:
            # 손 모양을 보지 않는다: 엄지가 충분히 길게 옆으로 향하면 그 방향이 곧 판정
            # 접힌 엄지(평범한 주먹)와 구분: 길게 펴져 있고, 검지 뿌리에서 멀고, 손가락 뿌리 폭 바깥으로 나와 있어야 한다
            near_index = math.hypot((lm[4].x - lm[5].x) * FRAME_W, (lm[4].y - lm[5].y) * FRAME_H)
            xs = [lm[i].x * FRAME_W for i in (5, 9, 13, 17)]
            tip_x = lm[4].x * FRAME_W
            outside = max(min(xs) - tip_x, tip_x - max(xs)) / hand_size
            info += f" near {near_index / hand_size:.2f} out {outside:.2f}"
            if length < THUMB_MIN_LEN * hand_size or near_index < THUMB_NEAR_MIN * hand_size:
                self.thumb_reason = f"thumb too short ({info})"
                return None
            if dy > 0 and angle >= THUMB_DOWN_ANGLE:
                self.thumb_reason = f"ok DOWN ({info})"
                return "DOWN"            # 엄지 아래: 뒤로가기 (좌우 판정과 별개)
            if THUMB_OUTSIDE > 0 and outside < THUMB_OUTSIDE:
                self.thumb_reason = f"thumb folded over fist ({info})"
                return None
            if not sideways:
                self.thumb_reason = f"thumb not sideways ({info})"
                return None
            self.thumb_reason = f"ok ({info})"
            return "RIGHT" if dx > 0 else "LEFT"

        if folded < THUMB_FOLD_FINGERS:
            self.thumb_reason = f"fingers not folded ({info})"
            return None
        if not sideways:
            self.thumb_reason = f"thumb not sideways ({info})"
            return None
        # 엄지가 달린 쪽(검지 뿌리가 새끼 뿌리보다 있는 쪽)으로 펴면 '바깥쪽', 반대로 손바닥을 가로질러 펴면 '안쪽'
        thumb_side = lm[5].x - lm[17].x
        outward = dx * thumb_side > 0
        if outward:
            near_index = math.hypot((lm[4].x - lm[5].x) * FRAME_W, (lm[4].y - lm[5].y) * FRAME_H)
            if length < THUMB_MIN_LEN * hand_size or near_index < THUMB_MIN_LEN * hand_size:
                self.thumb_reason = f"thumb too short ({info})"
                return None
        else:
            if not THUMB_ALLOW_INWARD or length < THUMB_INWARD_MIN_LEN * hand_size:
                self.thumb_reason = f"inward too short ({info})"
                return None
        self.thumb_reason = f"ok ({info})"
        return "RIGHT" if dx > 0 else "LEFT"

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
        self.prev_ref[label] = None
        self.vy[label] = 0.0
        self.thumb_until[label] = -1e9

    def process(self, frame, prev_y_dict, draw=True, timestamp=None):
        now = timestamp if timestamp is not None else time.perf_counter()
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

                # 판정 우선순위: OPEN이 기본 -> 주먹을 쥐면 그때 엄지를 본다
                #   엄지가 보이면(옆으로 펴짐) 무조건 THUMB, 안 보이면 FIST. (펼친 손의 엄지는 보지 않음)
                thumb = None
                # 주먹으로 확정됐거나, 손가락 3개 이상이 접혀 있으면(엄지를 아래로 돌리면 주먹 판정이 흔들릴 수 있음) 엄지를 본다
                folded_now = self.count_folded(hand_landmarks)
                if shape == "FIST" or folded_now >= 3:
                    thumb = self.thumb_direction(hand_landmarks)
                    if thumb:
                        self.thumb_until[label] = now + THUMB_STICKY
                    if now < self.thumb_until[label]:
                        shape = "THUMB"     # HIT/HOLD 입력 없음. 주먹 상태(confirmed_shape)는 그대로 유지
                else:
                    self.thumb_until[label] = -1e9
                    self.thumb_reason = f"skipped: not a fist (shape {shape}, fold {folded_now})"

                lane = lane_of(cx)
                in_hold_zone = cy >= FIST_ZONE_TOP

                # 손바닥의 가장 아래 점과 그 속도 (시간 기준: fps가 달라져도 같은 값)
                ref_y = max(hand_landmarks.landmark[i].y for i in PALM_POINTS) * FRAME_H
                prev = self.prev_ref[label]
                if prev is None:
                    vy = 0.0
                else:
                    dt = max(now - prev[0], 1 / 120)
                    vy = 0.5 * self.vy[label] + 0.5 * (ref_y - prev[1]) / dt
                self.prev_ref[label] = (now, ref_y)
                self.vy[label] = vy

                in_pad = ref_y >= HIT_TRIGGER_Y
                # 빠르게 내려오는 중이면 다음 프레임에 이미 카메라 밖일 수 있으므로 넘을 것을 미리 판정
                will_cross = vy >= FAST_VY and ref_y + vy * LOOKAHEAD_SEC >= HIT_TRIGGER_Y

                # HIT 유지 타이머 감소
                if self.hit_timer[label] > 0:
                    self.hit_timer[label] -= 1
                    if self.hit_timer[label] == 0:
                        self.hit_lane[label] = None

                # 기준선 위로 충분히 올라가면 다음에 다시 HIT 가능
                if ref_y < HIT_TRIGGER_Y - REARM_MARGIN:
                    self.pad_lane[label] = None

                hit_event = False
                if shape == "FIST":
                    self.hit_timer[label] = 0
                    self.hit_lane[label] = None
                    if in_pad:
                        self.pad_lane[label] = lane  # 주먹으로 패드에 있다가 펴도 HIT로 안 치게 함
                    action = "HOLD (FIST)"
                elif shape == "THUMB":
                    self.hit_timer[label] = 0
                    self.hit_lane[label] = None
                    action = "THUMB"
                else:
                    # HIT 트리거: OPEN 상태 + 기준선을 넘음(또는 곧 넘을 것으로 예측) + 중복 방지 간격
                    if ((in_pad or will_cross) and self.pad_lane[label] != lane
                            and now - self.last_hit_time[label] >= HIT_MIN_INTERVAL):
                        self.pad_lane[label] = lane
                        self.hit_timer[label] = HIT_HOLD_FRAMES
                        self.hit_lane[label] = lane
                        self.last_hit_time[label] = now
                        hit_event = True
                    action = "HIT!" if self.hit_timer[label] > 0 else "NONE"

                prev_y_dict[label] = cy
                self.last_seen[label] = dict(cx=cx, cy=cy, lane=lane, ref_y=ref_y, vy=vy, shape=shape)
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
                    "ref_y": ref_y,                        # 손바닥 가장 아래 점의 y (판정 기준)
                    "vy": vy,                              # 아래 방향 속도(px/s)
                    "thumb": thumb,                        # 엄지를 옆으로 폈으면 LEFT/RIGHT
                    "thumb_reason": self.thumb_reason,
                    "lost": False,
                })

        for lbl in ("Left", "Right"):
            if lbl not in current_labels:
                # 빠르게 내려치다가 카메라 밖으로 나가 인식이 끊긴 경우: 그 직전 위치/속도로 HIT 인정
                info = self.last_seen[lbl]
                if (info is not None and info["shape"] == "OPEN" and self.pad_lane[lbl] is None
                        and info["vy"] >= LOST_VY and info["ref_y"] >= LOST_MIN_Y
                        and now - self.last_hit_time[lbl] >= HIT_MIN_INTERVAL):
                    self.last_hit_time[lbl] = now
                    hands_data.append({
                        "label": lbl, "center": (info["cx"], info["cy"]), "shape": "OPEN",
                        "action": "HIT!", "dy": 0, "lane": info["lane"], "in_pad": True,
                        "in_hold_zone": True, "hit_event": True, "hit_lane": info["lane"],
                        "ref_y": info["ref_y"], "vy": info["vy"], "thumb": None, "lost": True,
                    })
                self.last_seen[lbl] = None   # 끊긴 첫 프레임에만 판단
                self._reset_hand(lbl, prev_y_dict)

        return frame, hands_data


# ---------------------------------------------------------------------------
# 화면 출력 (게임 interface 쪽 패드 그리기와 동일한 모양/색)
# ---------------------------------------------------------------------------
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

    cv2.line(frame, (0, HIT_TRIGGER_Y), (FRAME_W - 1, HIT_TRIGGER_Y), (90, 90, 230), 1)
    cv2.putText(frame, "HIT line", (10, HIT_TRIGGER_Y - 6),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (120, 120, 255), 1, cv2.LINE_AA)
    cv2.line(frame, (0, FIST_ZONE_TOP), (FRAME_W - 1, FIST_ZONE_TOP), (155, 165, 175), 1)
    cv2.putText(frame, "HOLD zone", (527, FIST_ZONE_TOP + 16),
                cv2.FONT_HERSHEY_SIMPLEX, 0.45, (210, 210, 210), 1, cv2.LINE_AA)

    renderer.draw(frame, strengths)


class MenuGestures:
    """게임 시작 전(메뉴/보정) 제스처 인식.

    - 열린 손으로 옆으로 쓸기  -> "LEFT" / "RIGHT" (메뉴 이동)
    - 주먹을 FIST_SELECT_SEC 유지 -> "SELECT" (선택)
    - 주먹에서 엄지를 아래로 THUMB_BACK_SEC 유지 -> "BACK" (뒤로가기)
    update()는 한 번에 이벤트 하나(또는 None)를 돌려준다.
    """

    def __init__(self):
        self.progress = {"select": 0.0, "back": 0.0}
        self.reset()

    def reset(self):
        self.history = {lbl: deque() for lbl in HAND_LABELS}
        self.fist_since = {lbl: None for lbl in HAND_LABELS}
        self.select_latched = False     # 한 번 선택하면 주먹을 풀 때까지 재선택 방지
        self.back_latched = False
        self.swipe_ready_at = 0.0
        self.swipe_armed = {lbl: True for lbl in HAND_LABELS}
        self.vx_smooth = {lbl: 0.0 for lbl in HAND_LABELS}
        self.fist_run = {lbl: None for lbl in HAND_LABELS}
        self.thumb_dir = {lbl: None for lbl in HAND_LABELS}
        self.thumb_since = {lbl: 0.0 for lbl in HAND_LABELS}
        self.thumb_seen = {lbl: -1e9 for lbl in HAND_LABELS}
        self.thumb_debug = {}
        self.select_block_until = 0.0
        self.progress["thumb"] = 0.0
        self.progress["thumb_dir"] = None
        self.debug = {}                 # 손별 쓸기 판정 상태 (화면 표시용)
        self.last_swipe = ("-", -1e9)   # (방향, 시각)
        self.progress["select"] = self.progress["back"] = 0.0

    def update(self, hands_data, now, allow_select=True, allow_back=True):
        event = None
        seen = set()
        select_progress = back_progress = 0.0
        thumb_progress, thumb_dir_now = 0.0, None

        for hand in hands_data:
            lbl = hand["label"]
            seen.add(lbl)
            cx, cy = hand["center"]
            shape = hand["shape"]

            hist = self.history[lbl]
            hist.append((now, cx, cy))
            while hist and now - hist[0][0] > SWIPE_WINDOW:
                hist.popleft()

            # 0) 엄지를 옆으로 편 주먹 -> 이동 (THUMB_HOLD_SEC 유지, 계속 유지하면 THUMB_REPEAT_SEC마다 반복)
            thumb = hand.get("thumb")
            if thumb:
                self.thumb_seen[lbl] = now
                self.select_block_until = now + THUMB_SELECT_BLOCK
                if self.thumb_dir[lbl] != thumb:
                    self.thumb_dir[lbl], self.thumb_since[lbl] = thumb, now
            elif self.thumb_dir[lbl] is not None and now - self.thumb_seen[lbl] > THUMB_GRACE:
                self.thumb_dir[lbl] = None
            thumb_active = self.thumb_dir[lbl] is not None
            if thumb_active and self.thumb_dir[lbl] == "DOWN":
                # 엄지 아래 -> 뒤로 (THUMB_BACK_SEC 유지, 한 번 인정되면 엄지를 거둘 때까지 재발동 없음)
                if allow_back:
                    p = max(0.0, min(1.0, (now - self.thumb_since[lbl]) / THUMB_BACK_SEC))
                    back_progress = max(back_progress, p)
                    if p >= 1.0 and not self.back_latched:
                        self.back_latched = True
                        event = event or "BACK"
            elif thumb_active:
                p = max(0.0, min(1.0, (now - self.thumb_since[lbl]) / THUMB_HOLD_SEC))
                if p > thumb_progress:
                    thumb_progress, thumb_dir_now = p, self.thumb_dir[lbl]
                if p >= 1.0:
                    event = event or self.thumb_dir[lbl]
                    # 계속 유지하면 THUMB_REPEAT_SEC 뒤에 다시 이동
                    self.thumb_since[lbl] = now + THUMB_REPEAT_SEC - THUMB_HOLD_SEC
            self.thumb_debug[lbl] = f"{lbl[0]} thumb: {self.thumb_dir[lbl] or '-'}  {hand.get('thumb_reason', '')}"

            # 1) 주먹 유지 -> 선택 (엄지를 옆으로 펴고 있을 땐 선택으로 세지 않음)
            if shape == "FIST" and allow_select and not thumb_active and now >= self.select_block_until:
                if self.fist_since[lbl] is None:
                    self.fist_since[lbl] = now
                p = min(1.0, (now - self.fist_since[lbl]) / FIST_SELECT_SEC)
                select_progress = max(select_progress, p)
                if p >= 1.0 and not self.select_latched:
                    self.select_latched = True
                    event = event or "SELECT"
            else:
                self.fist_since[lbl] = None

            # 2) 옆으로 쓸기 -> 이동 (최근 SWIPE_WINDOW초 안의 '가장 왼쪽/오른쪽 지점'에서 지금까지의 이동량과 속도)
            if shape == "FIST":
                if self.fist_run[lbl] is None:
                    self.fist_run[lbl] = now
            else:
                self.fist_run[lbl] = None
            fist_blocked = self.fist_run[lbl] is not None and now - self.fist_run[lbl] >= SWIPE_FIST_BLOCK

            swipe_on = ENABLE_OPEN_SWIPE and not thumb_active
            if len(hist) >= 2:
                (t_a, x_a, _), (t_b, x_b, _) = hist[-2], hist[-1]
                vx = (x_b - x_a) / max(t_b - t_a, 1 / 120)
                self.vx_smooth[lbl] = 0.5 * self.vx_smooth[lbl] + 0.5 * vx
            if not self.swipe_armed[lbl] and now >= self.swipe_ready_at and (
                    abs(self.vx_smooth[lbl]) < SWIPE_REARM_SPEED
                    or now >= self.swipe_ready_at + SWIPE_REARM_TIMEOUT):
                self.swipe_armed[lbl] = True
                # 방금 쓴 동작이 다시 쓸기로 잡히지 않도록, 다시 활성화되는 순간부터 새로 기록한다
                hist.clear()
                hist.append((now, cx, cy))

            reason = "-"
            if swipe_on and len(hist) >= 2:
                # 같은 x가 여러 개면(멈춰 있던 구간) 가장 최근 것을 '출발점'으로 본다 -> 속도가 과소평가되지 않음
                i_min = min(range(len(hist)), key=lambda k: (hist[k][1], -k))
                i_max = max(range(len(hist)), key=lambda k: (hist[k][1], k))
                dx_r, dx_l = cx - hist[i_min][1], hist[i_max][1] - cx
                if dx_r >= dx_l:
                    direction, i0, dx = "RIGHT", i_min, dx_r
                else:
                    direction, i0, dx = "LEFT", i_max, dx_l
                dt = max(now - hist[i0][0], 1 / 60)
                speed = dx / dt
                drift = abs(cy - hist[i0][2])
                last_dir, last_t = self.last_swipe
                opposite = last_dir in ("LEFT", "RIGHT") and direction != last_dir
                since = now - last_t
                need_px, need_speed = SWIPE_MIN_PX, SWIPE_MIN_SPEED
                if opposite and since < SWIPE_RETURN_STRICT:
                    need_px, need_speed = SWIPE_MIN_PX * SWIPE_RETURN_FACTOR, SWIPE_MIN_SPEED * SWIPE_RETURN_FACTOR
                if opposite and since < SWIPE_RETURN_BLOCK:
                    reason = "return (ignored)"
                elif now < self.swipe_ready_at:
                    reason = "cooldown"
                elif not self.swipe_armed[lbl]:
                    reason = "wait stop"
                elif fist_blocked:
                    reason = "fist"
                elif dx < need_px:
                    reason = f"short {dx:.0f}/{need_px:.0f}px"
                elif speed < need_speed:
                    reason = f"slow {speed:.0f}/{need_speed:.0f}px/s"
                elif drift > SWIPE_MAX_DRIFT * dx:
                    reason = "diagonal"
                else:
                    reason = f"SWIPE {direction}"
                    event = event or direction
                    self.swipe_ready_at = now + SWIPE_COOLDOWN
                    self.swipe_armed[lbl] = False
                    self.last_swipe = (direction, now)
                    hist.clear()
                self.debug[lbl] = f"{lbl[0]}: dx {dx:.0f} v {speed:.0f} -> {reason}"


        # 화면에서 사라진 손은 기록 초기화 (다시 나타날 때 순간이동을 쓸기로 오인하지 않게)
        for lbl in HAND_LABELS:
            if lbl not in seen:
                self.history[lbl].clear()
                self.vx_smooth[lbl] = 0.0
                self.thumb_dir[lbl] = None
                self.thumb_debug.pop(lbl, None)
                self.fist_run[lbl] = None
                self.swipe_armed[lbl] = True
                self.debug.pop(lbl, None)
                self.fist_since[lbl] = None

        if all(v is None for v in self.fist_since.values()):
            self.select_latched = False
        if not any(d == "DOWN" for d in self.thumb_dir.values()):
            self.back_latched = False

        self.progress["select"] = select_progress
        self.progress["back"] = back_progress
        self.progress["thumb"] = thumb_progress
        self.progress["thumb_dir"] = thumb_dir_now
        return event


def draw_progress_bar(frame, x, y, w, ratio, color):
    cv2.rectangle(frame, (x, y), (x + w, y + 8), (60, 60, 60), 1)
    if ratio > 0:
        cv2.rectangle(frame, (x, y), (x + int(w * ratio), y + 8), color, -1)


def draw_menu(frame, index, progress):
    font = cv2.FONT_HERSHEY_SIMPLEX
    cv2.putText(frame, "HAND BEAT", (FRAME_W // 2 - 115, 90), font, 1.4, (255, 255, 255), 3, cv2.LINE_AA)

    box_w, box_h, gap = 170, 70, 20
    total = len(MENU_ITEMS) * box_w + (len(MENU_ITEMS) - 1) * gap
    x0, y0 = (FRAME_W - total) // 2, 170
    for i, name in enumerate(MENU_ITEMS):
        x = x0 + i * (box_w + gap)
        selected = i == index
        color = (245, 235, 130) if selected else (120, 120, 120)
        cv2.rectangle(frame, (x, y0), (x + box_w, y0 + box_h), color, 4 if selected else 1)
        size = cv2.getTextSize(name, font, 0.8, 2)[0]
        cv2.putText(frame, name, (x + (box_w - size[0]) // 2, y0 + (box_h + size[1]) // 2),
                    font, 0.8, color, 2, cv2.LINE_AA)
        if selected:
            draw_progress_bar(frame, x, y0 + box_h + 10, box_w, progress["select"], (130, 245, 130))

    hints = ("Thumb sideways (fist) left / right : move",
             "Swipe open hand left / right : move",
             "Hold FIST : select",
             "(In CALIBRATE) FIST + thumb DOWN : back")
    for k, line in enumerate(hints):
        cv2.putText(frame, line, (60, 310 + 28 * k), font, 0.55, (230, 230, 230), 1, cv2.LINE_AA)


def main():
    global THUMB_MIN_LEN, THUMB_OUTSIDE
    cam = CameraStream(0)
    if not cam.isOpened():
        raise RuntimeError("Cannot open webcam.")
    cam.start()

    tracker = HandShapeTracker()
    effects = PadEffects()
    renderer = PadRenderer()
    gestures = MenuGestures()
    prev_y_dict = {"Left": FRAME_H // 2, "Right": FRAME_H // 2}
    draw_landmarks = False      # 'L' 키로 켜고 끔 (랜드마크 그리기는 꽤 무거움)

    mode = "MENU"               # MENU / PLAY / CALIB   ('M' 키: 어느 모드에서든 메뉴로)
    menu_index = 0
    hit_count = 0

    frames = 0
    infer_sum = draw_sum = 0.0
    stat_text = "FPS: --"
    t_fps = time.perf_counter()

    def switch_mode(new_mode):
        nonlocal mode, hit_count
        mode = new_mode
        hit_count = 0
        gestures.reset()
        effects.strikes = [-float('inf')] * LANE_COUNT

    try:
        while True:
            frame = cam.read()
            if frame is None:
                if cv2.waitKey(1) & 0xFF == 27:
                    break
                continue

            t0 = time.perf_counter()
            frame, hands_data = tracker.process(frame, prev_y_dict, draw=draw_landmarks, timestamp=cam.last_frame_time)
            t1 = time.perf_counter()
            now_t = time.monotonic()

            quit_requested = False
            if mode == "MENU":
                event = gestures.update(hands_data, now_t, allow_select=True, allow_back=False)
                if event == "LEFT":
                    menu_index = (menu_index - 1) % len(MENU_ITEMS)
                elif event == "RIGHT":
                    menu_index = (menu_index + 1) % len(MENU_ITEMS)
                elif event == "SELECT":
                    choice = MENU_ITEMS[menu_index]
                    if choice == "QUIT":
                        quit_requested = True
                    else:
                        switch_mode("PLAY" if choice == "START" else "CALIB")
                frame = cv2.convertScaleAbs(frame, alpha=0.35)   # 메뉴 글씨가 잘 보이게 배경을 어둡게
                draw_menu(frame, menu_index, gestures.progress)
                # 쓸기 판정 디버그: 왜 인식이 안 됐는지(너무 짧음/느림/비스듬함...)와 마지막 쓸기 결과
                direction, when = gestures.last_swipe
                recent = now_t - when < 0.8
                cv2.putText(frame, f"SWIPE: {direction if recent else '-'}", (10, FRAME_H - 70),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.8, (0, 255, 0) if recent else (140, 140, 140), 2, cv2.LINE_AA)
                cv2.putText(frame, f"thumb len>={THUMB_MIN_LEN:.2f} (U/J)  out>={THUMB_OUTSIDE:.2f} (I/K)",
                            (10, FRAME_H - 8), cv2.FONT_HERSHEY_SIMPLEX, 0.45, (200, 200, 120), 1, cv2.LINE_AA)
                if gestures.progress["thumb"] > 0:
                    cv2.putText(frame, f"THUMB {gestures.progress['thumb_dir']}", (FRAME_W // 2 - 70, FRAME_H - 110),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.8, (245, 235, 130), 2, cv2.LINE_AA)
                    draw_progress_bar(frame, FRAME_W // 2 - 70, FRAME_H - 98, 140, gestures.progress["thumb"], (245, 235, 130))
                for k, text in enumerate(list(gestures.thumb_debug.values()) + list(gestures.debug.values())):
                    cv2.putText(frame, text, (10, FRAME_H - 40 + 20 * k - 20), cv2.FONT_HERSHEY_SIMPLEX,
                                0.5, (200, 255, 255), 1, cv2.LINE_AA)
            else:
                if mode == "CALIB":
                    # 보정 화면: HIT/HOLD를 연습하고, 위쪽에서 손을 멈추면 메뉴로 복귀
                    # (PLAY 중에는 손을 자주 올리므로 뒤로가기 제스처를 쓰지 않음 -> 'M' 키)
                    if gestures.update(hands_data, now_t, allow_select=False, allow_back=True) == "BACK":
                        switch_mode("MENU")

                held_lanes = set()
                for hand in hands_data:
                    if hand["hit_event"]:
                        effects.trigger(hand["hit_lane"], now_t)      # HIT 순간 패드가 파랗게 켜짐
                        hit_count += 1
                    if hand["shape"] == "FIST" and hand["in_hold_zone"]:
                        held_lanes.add(hand["lane"])                   # HOLD 중에는 계속 켜짐

                draw_zones(frame, renderer, effects.strengths(now_t, held_lanes))
                if mode == "CALIB":
                    cv2.putText(frame, f"CALIBRATE: try HIT and HOLD   HITS: {hit_count}", (10, 50),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1, cv2.LINE_AA)
                    cv2.putText(frame, "BACK: fist + thumb down (hold)", (10, 72),
                                cv2.FONT_HERSHEY_SIMPLEX, 0.5, (200, 200, 200), 1, cv2.LINE_AA)
                    draw_progress_bar(frame, 10, 80, 200, gestures.progress["back"], (130, 245, 245))
                    # 엄지 판정 디버그 (뒤로가기가 안 될 때 이유 확인용)
                    for k, text in enumerate(gestures.thumb_debug.values()):
                        cv2.putText(frame, text, (10, 112 + 20 * k), cv2.FONT_HERSHEY_SIMPLEX,
                                    0.5, (200, 255, 255), 1, cv2.LINE_AA)
                    cv2.putText(frame, f"BACK {gestures.progress['back'] * 100:.0f}%   thumb len>={THUMB_MIN_LEN:.2f} (U/J)",
                                (10, 112 + 20 * max(1, len(gestures.thumb_debug))), cv2.FONT_HERSHEY_SIMPLEX,
                                0.5, (200, 200, 120), 1, cv2.LINE_AA)

            for hand in hands_data:
                cx, cy = hand["center"]
                action = hand["action"] if mode != "MENU" else hand["shape"]
                color = (0, 255, 0) if action == "HIT!" else (
                    (0, 0, 255) if ("HOLD" in action or action == "FIST") else (255, 255, 255)
                )
                cv2.circle(frame, (cx, cy), 16, color, 2)
                cv2.circle(frame, (cx, cy), 8, (255, 255, 255), -1)
                extra = "" if mode == "MENU" else f"  vy {hand['vy']:.0f}" + (" LOST" if hand["lost"] else "")
                cv2.putText(frame, f"{hand['label']}: {action}{extra}", (cx - 50, cy - 24),
                            cv2.FONT_HERSHEY_SIMPLEX, 0.6, color, 2)

            t2 = time.perf_counter()
            infer_sum += (t1 - t0) * 1000
            draw_sum += (t2 - t1) * 1000
            frames += 1
            if t2 - t_fps >= 1.0:
                stat_text = (f"FPS: {frames / (t2 - t_fps):.1f}  infer: {infer_sum / frames:.1f} ms"
                             f"  draw: {draw_sum / frames:.1f} ms")
                frames, infer_sum, draw_sum, t_fps = 0, 0.0, 0.0, t2
            cv2.putText(frame, f"[{mode}] {stat_text}", (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            cv2.imshow("Hand Beat - Motion Test", frame)
            key = cv2.waitKey(1) & 0xFF
            if key == 27 or quit_requested:
                break
            if key in (ord("l"), ord("L")):
                draw_landmarks = not draw_landmarks
            # 엄지 판정 실시간 조절 (U/J: 길이, I/K: 바깥으로 나온 정도)
            if key in (ord("u"), ord("U")):
                THUMB_MIN_LEN = round(THUMB_MIN_LEN + 0.05, 2)
            elif key in (ord("j"), ord("J")):
                THUMB_MIN_LEN = max(0.2, round(THUMB_MIN_LEN - 0.05, 2))
            elif key in (ord("i"), ord("I")):
                THUMB_OUTSIDE = round(THUMB_OUTSIDE + 0.05, 2)
            elif key in (ord("k"), ord("K")):
                THUMB_OUTSIDE = max(0.0, round(THUMB_OUTSIDE - 0.05, 2))
            if key in (ord("m"), ord("M")) and mode != "MENU":
                switch_mode("MENU")
    finally:
        cam.release()
        tracker.hands.close()
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()