"""Capture webcam frames with MediaPipe hand tracking.

main 브랜치의 모듈 인터페이스(configure / read / close)를 유지하면서
add-HandMotion의 FIST 히스테리시스 + 좌표 기반 HIT 판정 로직을 통합하고,
속도 최적화(가벼운 모델, 축소 추론, 스레드 캡처)를 적용한 버전.

HIT 판정: 손바닥 중심(랜드마크 9번)이 패드 영역(PAD_TOP_Y 아래)에 새로 들어올 때마다 발생.
(준비선을 넘길 필요 없음, 다른 레인 패드로 옮겨가도 발생)
"""
import math
import threading
import time

import cv2

# 게임과 같은 좌표를 쓰기 위해 settings.py에서 가져온다 (import 실패 시 README 기준 기본값)
try:
    from settings import FIST_ZONE_TOP, HIT_Y
except ImportError:
    HIT_Y, FIST_ZONE_TOP = 425, 350

LABELS = ("Left", "Right")

FRAME_W, FRAME_H = 640, 480    # 캡처 & 반환 프레임 크기
INFER_W, INFER_H = 320, 240    # MediaPipe 입력 크기 (landmark는 0~1 정규화라 좌표 계산엔 영향 없음)
DRAW_LANDMARKS = False         # 랜드마크 그리기는 무거워서 기본은 끔 (디버깅할 때만 True)

# ---- 좌표 기반 HIT 판정 설정 ----
LANE_COUNT = 4
LANE_W = FRAME_W // LANE_COUNT   # 160
PAD_TOP_Y = HIT_Y - 17           # 패드 윗변: 손 중심이 이 아래로 들어오면 HIT
                                 # (너무 낮게 느껴지면 HIT_Y - 60 처럼 올려서 조정)
HIT_HOLD_FRAMES = 5              # HIT! 상태 유지 프레임 수


def lane_of(cx):
    return min(max(int(cx // LANE_W), 0), LANE_COUNT - 1)


class HandShapeTracker:
    def __init__(self):
        # 키보드 모드에서는 mediapipe 없이도 실행되도록 지연 import 유지
        import mediapipe as mp

        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            model_complexity=0,  # 가장 가벼운 landmark 모델 (기본값 1보다 훨씬 빠름)
            min_detection_confidence=0.65,
            min_tracking_confidence=0.65,
        )
        self.mp_draw = mp.solutions.drawing_utils

        self.confirmed_shape = {lbl: "OPEN" for lbl in LABELS}
        self.release_streak = {lbl: 0 for lbl in LABELS}
        self.hit_timer = {lbl: 0 for lbl in LABELS}
        self.hit_lane = {lbl: None for lbl in LABELS}
        # 손이 현재 들어가 있는 패드 레인 (패드 밖이면 None). 새 패드에 들어올 때마다 HIT 발생
        self.pad_lane = {lbl: None for lbl in LABELS}
        self.prev_y = {lbl: FRAME_H // 2 for lbl in LABELS}

    def _evaluate_fist(self, hand_landmarks, is_already_fist):
        """
        진입(is_already_fist=False)은 엄격하게,
        유지(is_already_fist=True)는 각도가 틀어져도 안 풀리게 느슨하게 판정 (히스테리시스)
        """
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

            if ratio_mcp < ratio_mcp_th or (
                ratio_base < ratio_base_th and ratio_wrist < ratio_wrist_th
            ):
                folded_count += 1
                if folded_count >= required_fingers:  # 필요한 개수를 채우면 바로 종료
                    return True

        return False

    def update_shape(self, label, hand_landmarks, dy):
        currently_fist = self.confirmed_shape[label] == "FIST"
        detected_fist = self._evaluate_fist(hand_landmarks, currently_fist)

        # 손을 빠르게 내리는 순간 관절 겹침으로 인한 순간 FIST 진입 차단
        if not currently_fist and detected_fist and dy > 6:
            detected_fist = False

        if not currently_fist:
            if detected_fist:
                self.confirmed_shape[label] = "FIST"
                self.release_streak[label] = 0
        else:
            # FIST 유지 중에는 연속 4프레임 이상 펴져야만 해제
            if not detected_fist:
                self.release_streak[label] += 1
                if self.release_streak[label] >= 4:
                    self.confirmed_shape[label] = "OPEN"
                    self.release_streak[label] = 0
            else:
                self.release_streak[label] = 0

        return self.confirmed_shape[label]

    def _reset_hand(self, label):
        self.prev_y[label] = FRAME_H // 2
        self.confirmed_shape[label] = "OPEN"
        self.release_streak[label] = 0
        self.hit_timer[label] = 0
        self.hit_lane[label] = None
        self.pad_lane[label] = None

    def process(self, frame):
        frame = cv2.flip(frame, 1)
        if frame.shape[1] != FRAME_W or frame.shape[0] != FRAME_H:
            frame = cv2.resize(frame, (FRAME_W, FRAME_H))

        # 추론은 작은 이미지로, 화면 표시와 좌표 계산은 원래 프레임 기준
        small = cv2.resize(frame, (INFER_W, INFER_H), interpolation=cv2.INTER_LINEAR)
        rgb_frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        rgb_frame.flags.writeable = False  # MediaPipe 내부 복사 방지
        results = self.hands.process(rgb_frame)

        hands_data = []
        current_labels = []

        if results.multi_hand_landmarks and results.multi_handedness:
            for hand_landmarks, handedness in zip(
                results.multi_hand_landmarks, results.multi_handedness
            ):
                label = handedness.classification[0].label
                if label in current_labels:
                    # 같은 라벨이 두 번 잡히면 상태가 꼬이므로 두 번째 손은 건너뜀
                    continue
                current_labels.append(label)

                if DRAW_LANDMARKS:
                    self.mp_draw.draw_landmarks(
                        frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS
                    )

                palm = hand_landmarks.landmark[9]  # Middle-finger MCP
                cx, cy = int(palm.x * FRAME_W), int(palm.y * FRAME_H)

                dy = cy - self.prev_y.get(label, cy)
                shape = self.update_shape(label, hand_landmarks, dy)

                lane = lane_of(cx)
                in_pad = cy >= PAD_TOP_Y
                in_hold_zone = cy >= FIST_ZONE_TOP

                # HIT 유지 타이머 감소
                if self.hit_timer[label] > 0:
                    self.hit_timer[label] -= 1
                    if self.hit_timer[label] == 0:
                        self.hit_lane[label] = None

                # 패드 밖으로 나가면 다음에 들어올 때 다시 HIT 가능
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

                self.prev_y[label] = cy

                hands_data.append({
                    "label": label,
                    "center": (cx, cy),
                    "shape": shape,    # main과 호환: "FIST" / "OPEN"
                    "action": action,  # 추가: "HIT!" / "HOLD (FIST)" / "NONE"
                    "dy": dy,          # 추가: 프레임 간 y 이동량
                    "lane": lane,                       # 추가: 현재 손이 있는 레인 (0~3)
                    "in_pad": in_pad,                   # 추가: 패드 영역 안인지
                    "in_hold_zone": in_hold_zone,       # 추가: HOLD 영역(FIST_ZONE_TOP 아래)인지
                    "hit_event": hit_event,             # 추가: HIT가 '이번 프레임에' 발생했는지 (1회성)
                    "hit_lane": self.hit_lane[label],   # 추가: HIT!일 때 맞힌 레인 (아니면 None)
                })

        # 사라진 손은 상태 초기화
        for lbl in LABELS:
            if lbl not in current_labels:
                self._reset_hand(lbl)

        return frame, hands_data


class _FrameGrabber:
    """카메라 읽기를 별도 스레드로 돌려서, 추론 중에도 다음 프레임을 미리 받아둔다.

    항상 '가장 최신 프레임'만 보관하므로 지연이 쌓이지 않고,
    같은 프레임을 두 번 처리하는 일도 없다.
    """

    def __init__(self, camera):
        self.camera = camera
        self._lock = threading.Lock()
        self._new = threading.Event()
        self._stop = threading.Event()
        self._frame = None
        self._thread = threading.Thread(target=self._loop, daemon=True)
        self._thread.start()

    def _loop(self):
        while not self._stop.is_set():
            ok, frame = self.camera.read()
            if not ok or frame is None:
                # 읽기 실패: 대기 중인 get()을 깨우고 종료 (get은 None 반환)
                with self._lock:
                    self._frame = None
                    self._new.set()
                return
            with self._lock:
                self._frame = frame
                self._new.set()

    def get(self, timeout=1.0):
        """새 프레임이 올 때까지 대기. 실패/타임아웃이면 None."""
        if not self._new.wait(timeout):
            return None
        with self._lock:
            frame, self._frame = self._frame, None
            self._new.clear()
        return frame

    def stop(self):
        self._stop.set()
        self._thread.join(timeout=1.0)


tracker = None
_grabber = None


def _tune_camera(camera):
    """카메라 속성 최적화. 지원하지 않는 카메라는 조용히 무시된다."""
    try:
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
        camera.set(cv2.CAP_PROP_FPS, 30)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)  # 오래된 프레임이 쌓이는 것 방지
    except Exception:
        pass


def configure(camera):
    global tracker, _grabber
    if not camera.isOpened():
        raise RuntimeError('Cannot open webcam. Try --keyboard or --camera 1.')

    if tracker is None:
        tracker = HandShapeTracker()

    if _grabber is None:
        _tune_camera(camera)
        _grabber = _FrameGrabber(camera)


def close():
    global tracker, _grabber
    if _grabber is not None:
        active_grabber, _grabber = _grabber, None
        active_grabber.stop()  # 카메라 release 전에 스레드를 먼저 정리

    if tracker is not None:
        active_tracker, tracker = tracker, None
        active_tracker.hands.close()


def read(camera):
    if tracker is None or _grabber is None:
        configure(camera)

    frame = _grabber.get()
    if frame is None:
        return None, []
    return tracker.process(frame)


def main():
    """단독 테스트용: 프로젝트 루트에서 `python -m vision.webcam` (경로에 맞게 수정)"""
    cap = cv2.VideoCapture(0, cv2.CAP_DSHOW)  # Windows는 DSHOW가 지연이 적은 경우가 많음
    configure(cap)

    frames = 0
    infer_ms_sum = 0.0
    fps_text = "FPS: --  frame: -- ms"
    t_fps = time.perf_counter()

    try:
        while True:
            t0 = time.perf_counter()
            frame, hands_data = read(cap)
            if frame is None:
                break
            infer_ms_sum += (time.perf_counter() - t0) * 1000
            frames += 1

            for hand in hands_data:
                cx, cy = hand["center"]
                action = hand["action"]
                color = (0, 255, 0) if action == "HIT!" else (
                    (0, 0, 255) if "HOLD" in action else (255, 255, 255)
                )
                cv2.circle(frame, (cx, cy), 16, color, 2)
                cv2.circle(frame, (cx, cy), 8, (255, 255, 255), -1)
                cv2.putText(
                    frame, f"{hand['label']}: {action}", (cx - 50, cy - 24),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.7, color, 2,
                )

            now = time.perf_counter()
            if now - t_fps >= 1.0:
                fps_text = f"FPS: {frames / (now - t_fps):.1f}  frame: {infer_ms_sum / frames:.1f} ms"
                frames, infer_ms_sum, t_fps = 0, 0.0, now
            cv2.putText(frame, fps_text, (10, 24), cv2.FONT_HERSHEY_SIMPLEX, 0.6, (0, 255, 255), 2)

            cv2.imshow("Hand Beat - Motion Test", frame)
            if cv2.waitKey(1) & 0xFF == 27:  # ESC
                break
    finally:
        close()        # grabber 스레드를 먼저 정리한 뒤
        cap.release()  # 카메라 해제
        cv2.destroyAllWindows()


if __name__ == "__main__":
    main()