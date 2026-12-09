"""Capture webcam frames with MediaPipe hand tracking.

vision/webcam.py 대체용 (main과 같은 인터페이스: configure / read / close).

main 버전과 달라진 점 (FPS 개선):
- 카메라 읽기 + MediaPipe 추론을 별도 스레드에서 돌리고, 게임 루프의 read()는 가장 최근 결과를 바로 돌려준다.
  -> 추론이 느려져도 게임 화면/입력 처리가 같이 멈추지 않는다.
- model_complexity=0 (가장 가벼운 모델), 추론은 320x240으로 줄여서 수행 (landmark는 0~1 정규화라 좌표엔 영향 없음)
- 카메라를 MJPG + BUFFERSIZE=1 로 설정 (프레임 전송 속도 향상, 오래된 프레임 누적 방지)
- RGB 변환 후 writeable=False (MediaPipe 내부 복사 방지)
손 모양 판정은 main보다 안정적인 버전(진입은 엄격/유지는 느슨한 기준 + 4프레임 해제 지연)이고, 반환 형식은 main과 동일하다.
"""
import threading
import time
from math import hypot

import cv2

FRAME_W, FRAME_H = 640, 480
INFER_W, INFER_H = 320, 240      # MediaPipe 입력 크기
DRAW_LANDMARKS = True            # 손 뼈대를 프레임에 그릴지 (끄면 약간 더 빨라짐)
MIN_DETECTION_CONFIDENCE = 0.6   # main은 0.7. 낮출수록 손을 더 잘 잡지만 오인식이 늘 수 있음
MIN_TRACKING_CONFIDENCE = 0.6
FIRST_FRAME_TIMEOUT = 1.0        # 첫 결과가 나올 때까지 read()가 기다리는 최대 시간(초)
RELEASE_FRAMES = 4               # 주먹을 풀었다고 인정하기까지 연속으로 '주먹 아님'이어야 하는 프레임 수 (클수록 HOLD가 안 끊김)
FIST_BLOCK_DY = 6                # 한 프레임에 이만큼(px) 이상 내려가는 중이면 새 주먹으로 인정하지 않음
FPS_LOG = False                   # True면 종료할 때 FPS 요약을 출력하고 FPS_LOG_FILE에 초당 기록을 저장
FPS_LOG_FILE = 'fps_log.csv'
MAX_READ_FAILURES = 30           # 카메라 읽기가 연속으로 이만큼 실패하면 read()가 (None, [])를 돌려줌


class _FpsStats:
    """프레임 시각을 기록해서 평균/최저 FPS를 계산한다. (게임 루프 = read() 호출, 추론 = 워커가 결과를 낸 시점)"""

    def __init__(self):
        self.t0 = time.perf_counter()
        self.loop = []
        self.infer = []
        self.lock = threading.Lock()

    def mark(self, kind):
        now = time.perf_counter() - self.t0
        with self.lock:
            (self.loop if kind == 'loop' else self.infer).append(now)

    @staticmethod
    def _per_second(times, seconds):
        counts = [0] * seconds
        for t in times:
            if int(t) < seconds:
                counts[int(t)] += 1
        return counts

    @staticmethod
    def _summary(name, times, seconds):
        if len(times) < 3:
            return f'{name}: 기록 부족'
        gaps = sorted(b - a for a, b in zip(times, times[1:]))
        per_sec = _FpsStats._per_second(times, seconds)[:-1] or [0]   # 마지막(불완전한) 1초는 제외
        avg = len(times) / max(times[-1] - times[0], 1e-6)
        worst = 1 / gaps[-1]
        low1 = 1 / gaps[int(len(gaps) * 0.99) - 1 if len(gaps) >= 100 else -1]
        return (f'{name}: 평균 {avg:.1f} | 1초 단위 최저 {min(per_sec)} | '
                f'1% low {low1:.1f} | 한 프레임 최저 {worst:.1f} FPS (프레임 {len(times)}개)')

    def report(self):
        with self.lock:
            loop, infer = list(self.loop), list(self.infer)
        end = max([0.0] + loop[-1:] + infer[-1:])
        seconds = int(end) + 1
        loop_ps, infer_ps = self._per_second(loop, seconds), self._per_second(infer, seconds)
        try:
            with open(FPS_LOG_FILE, 'w', encoding='utf-8') as f:
                f.write('second,game_loop_fps,hand_tracking_fps\n')
                for i in range(seconds - 1):       # 마지막 불완전한 1초 제외
                    f.write(f'{i},{loop_ps[i]},{infer_ps[i]}\n')
            saved = f'초당 기록 저장: {FPS_LOG_FILE}'
        except OSError as exc:
            saved = f'기록 저장 실패: {exc}'
        for name, times in (('게임 루프', loop), ('손 인식', infer)):
            worst = sorted(((b - a, a) for a, b in zip(times, times[1:])), reverse=True)[:3]
            if worst:
                print(f'[fps] {name} 가장 오래 멈춘 구간: ' +
                      ', '.join(f'{start:.1f}초 지점에서 {gap * 1000:.0f}ms' for gap, start in worst))
        print('[fps] ' + self._summary('게임 루프  ', loop, seconds))
        print('[fps] ' + self._summary('손 인식    ', infer, seconds))
        print('[fps] ' + saved)


_stats = None


class HandShapeTracker:
    def __init__(self):
        import mediapipe as mp

        self.mp_hands = mp.solutions.hands
        self.hands = self.mp_hands.Hands(
            static_image_mode=False,
            max_num_hands=2,
            model_complexity=0,
            min_detection_confidence=MIN_DETECTION_CONFIDENCE,
            min_tracking_confidence=MIN_TRACKING_CONFIDENCE,
        )
        self.mp_draw = mp.solutions.drawing_utils
        self.confirmed_shape = {"Left": "OPEN", "Right": "OPEN"}
        self.release_streak = {"Left": 0, "Right": 0}
        self.prev_y = {}

    def _evaluate_fist(self, hand_landmarks, is_already_fist):
        """주먹 여부. 이미 주먹인 상태에서는 기준을 느슨하게(유지), 아닌 상태에서는 엄격하게(진입) 적용한다."""
        lm = hand_landmarks.landmark
        wrist, mid_base = lm[0], lm[9]
        hand_size = max(hypot(mid_base.x - wrist.x, mid_base.y - wrist.y), 1e-6)

        ratio_mcp_th = 1.85 if is_already_fist else 1.48
        ratio_base_th = 1.25 if is_already_fist else 0.98
        ratio_wrist_th = 1.55 if is_already_fist else 1.30
        required_fingers = 2 if is_already_fist else 3

        folded_count = 0
        for mcp, pip, tip in ((5, 6, 8), (9, 10, 12), (13, 14, 16), (17, 18, 20)):
            p_mcp, p_pip, p_tip = lm[mcp], lm[pip], lm[tip]
            ratio_mcp = hypot(p_tip.x - p_mcp.x, p_tip.y - p_mcp.y) / max(
                hypot(p_pip.x - p_mcp.x, p_pip.y - p_mcp.y), 1e-6)
            ratio_base = hypot(p_tip.x - mid_base.x, p_tip.y - mid_base.y) / hand_size
            ratio_wrist = hypot(p_tip.x - wrist.x, p_tip.y - wrist.y) / hand_size
            if ratio_mcp < ratio_mcp_th or (ratio_base < ratio_base_th and ratio_wrist < ratio_wrist_th):
                folded_count += 1
                if folded_count >= required_fingers:
                    return True
        return False

    def update_shape(self, label, hand_landmarks, dy):
        """프레임마다 흔들리지 않도록 FIST/OPEN을 확정한다 (진입은 엄격, 해제는 RELEASE_FRAMES 연속 실패 시)."""
        currently_fist = self.confirmed_shape[label] == "FIST"
        detected_fist = self._evaluate_fist(hand_landmarks, currently_fist)

        # 손이 빠르게 내려가는 중(내려치기)에는 새로 주먹으로 바뀌지 않게 한다
        if not currently_fist and detected_fist and dy > FIST_BLOCK_DY:
            detected_fist = False

        if not currently_fist:
            if detected_fist:
                self.confirmed_shape[label] = "FIST"
                self.release_streak[label] = 0
        elif not detected_fist:
            self.release_streak[label] += 1
            if self.release_streak[label] >= RELEASE_FRAMES:
                self.confirmed_shape[label] = "OPEN"
                self.release_streak[label] = 0
        else:
            self.release_streak[label] = 0
        return self.confirmed_shape[label]

    def process(self, frame):
        frame = cv2.flip(frame, 1)
        if frame.shape[1] != FRAME_W or frame.shape[0] != FRAME_H:
            frame = cv2.resize(frame, (FRAME_W, FRAME_H))
        small = cv2.resize(frame, (INFER_W, INFER_H), interpolation=cv2.INTER_LINEAR)
        rgb_frame = cv2.cvtColor(small, cv2.COLOR_BGR2RGB)
        rgb_frame.flags.writeable = False
        results = self.hands.process(rgb_frame)

        hands_data = []
        if results.multi_hand_landmarks and results.multi_handedness:
            h, w, _ = frame.shape
            for hand_landmarks, handedness in zip(results.multi_hand_landmarks, results.multi_handedness):
                if DRAW_LANDMARKS:
                    self.mp_draw.draw_landmarks(frame, hand_landmarks, self.mp_hands.HAND_CONNECTIONS)

                hand_label = handedness.classification[0].label
                palm = hand_landmarks.landmark[9]  # Middle-finger MCP
                cx, cy = int(palm.x * w), int(palm.y * h)

                dy = cy - self.prev_y.get(hand_label, cy)
                self.prev_y[hand_label] = cy
                hands_data.append({
                    "label": hand_label,
                    "center": (cx, cy),
                    "shape": self.update_shape(hand_label, hand_landmarks, dy)
                })

        # 화면에서 사라진 손은 상태 초기화
        seen = {hand["label"] for hand in hands_data}
        for label in ("Left", "Right"):
            if label not in seen:
                self.confirmed_shape[label] = "OPEN"
                self.release_streak[label] = 0
                self.prev_y.pop(label, None)
        return frame, hands_data


class _Worker:
    """카메라 읽기 + 추론을 계속 돌리고 가장 최근 결과만 보관한다."""

    def __init__(self, camera, tracker):
        self.camera = camera
        self.tracker = tracker
        self.lock = threading.Lock()
        self.result = None            # (frame, hands)
        self.failed = False
        self.ready = threading.Event()
        self.stop_event = threading.Event()
        self.thread = threading.Thread(target=self._loop, name='hand-tracker', daemon=True)
        self.thread.start()

    def _loop(self):
        failures = 0
        while not self.stop_event.is_set():
            try:
                ok, frame = self.camera.read()
            except Exception:
                ok, frame = False, None
            if not ok or frame is None:
                failures += 1
                if failures >= MAX_READ_FAILURES:
                    with self.lock:
                        self.result, self.failed = None, True
                    self.ready.set()
                time.sleep(0.01)
                continue
            failures = 0
            try:
                result = self.tracker.process(frame)
            except Exception:
                time.sleep(0.01)
                continue
            with self.lock:
                self.result, self.failed = result, False
            self.ready.set()
            if _stats is not None:
                _stats.mark('infer')

    def latest(self):
        if not self.ready.wait(FIRST_FRAME_TIMEOUT):
            return None, []
        with self.lock:
            if self.failed or self.result is None:
                return None, []
            frame, hands = self.result
        # 같은 결과를 게임이 여러 번 읽어도 그린 내용이 쌓이지 않도록 복사본을 준다.
        return frame.copy(), [dict(hand) for hand in hands]

    def stop(self):
        self.stop_event.set()
        self.thread.join(timeout=1.0)


tracker = None
_worker = None


def _tune_camera(camera):
    """가능하면 MJPG + 작은 버퍼로 설정한다 (지원 안 하는 카메라는 조용히 무시됨)."""
    try:
        camera.set(cv2.CAP_PROP_FOURCC, cv2.VideoWriter_fourcc(*"MJPG"))
        camera.set(cv2.CAP_PROP_FRAME_WIDTH, FRAME_W)
        camera.set(cv2.CAP_PROP_FRAME_HEIGHT, FRAME_H)
        camera.set(cv2.CAP_PROP_FPS, 30)
        camera.set(cv2.CAP_PROP_BUFFERSIZE, 1)
    except Exception:
        pass


def configure(camera):
    global tracker, _worker, _stats
    if not camera.isOpened():
        raise RuntimeError('Cannot open webcam. Try --keyboard or --camera 1.')

    if tracker is None:
        tracker = HandShapeTracker()
    if FPS_LOG and _stats is None:
        _stats = _FpsStats()
    if _worker is None:
        _tune_camera(camera)
        _worker = _Worker(camera, tracker)


def close():
    global tracker, _worker, _stats
    if _stats is not None:
        report_stats, _stats = _stats, None
        report_stats.report()
    if _worker is not None:
        active_worker, _worker = _worker, None
        active_worker.stop()
    if tracker is not None:
        active_tracker, tracker = tracker, None
        active_tracker.hands.close()


def read(camera):
    if _stats is not None:
        _stats.mark('loop')
    if _worker is None:
        # configure()가 호출되지 않은 경우: main과 같은 방식으로 직접 읽는다.
        ok, frame = camera.read()
        if not ok or frame is None or tracker is None:
            return None, []
        return tracker.process(frame)
    return _worker.latest()