"""Hand gestures for the title / song-select / difficulty menus.

- 주먹을 쥐고 유지            -> `held` (초). 호출하는 쪽이 FIST_CONFIRM_SECONDS 이상이면 선택으로 처리한다.
- 주먹 + 엄지를 옆으로 유지   -> 좌우 이동 (왼쪽 -1 / 오른쪽 +1, 계속 유지하면 반복)
- 열린 손으로 옆으로 쓸기      -> 좌우 이동 (ENABLE_OPEN_SWIPE = False 로 끌 수 있음)
- 주먹 + 엄지를 아래로 유지   -> 뒤로가기 (`back` 이 그 프레임에서만 True)

손 정보(`hands`)는 vision/webcam.py가 돌려주는 dict 목록이다.
    {'label', 'center', 'shape': 'OPEN' | 'FIST' | 'THUMB', 'thumb': None | 'LEFT' | 'RIGHT' | 'DOWN'}
'thumb' 이 없는 손 정보(키보드 모드, 다른 webcam 구현)에서는 엄지 제스처만 동작하지 않는다.
"""
from collections import deque

HAND_LABELS = ('Left', 'Right')
FIST_CONFIRM_SECONDS = 0.8

ENABLE_OPEN_SWIPE = True       # 펼친 손 쓸기 사용 여부 (오입력이 많으면 False: 엄지 제스처만 사용)
SWIPE_WINDOW = 0.35            # 이 시간 안에서 '가장 왼쪽/오른쪽 지점 -> 지금'의 이동으로 쓸기를 판정
SWIPE_MIN_PX = 75              # 쓸기로 인정할 최소 가로 이동량(640px 화면 기준)
SWIPE_MIN_SPEED = 320          # px/s
SWIPE_MAX_DRIFT = 0.8          # (세로 이동 / 가로 이동) 상한
SWIPE_COOLDOWN = 0.35          # 같은 방향 연속 쓸기 최소 간격
SWIPE_REARM_SPEED = 180        # 쓴 뒤 가로 속도가 이 값 아래로 떨어져야(손이 멈춰야) 다시 쓸 수 있음
SWIPE_REARM_TIMEOUT = 0.25     # ...멈추지 않아도 쿨다운 후 이 시간이 지나면 다시 가능
SWIPE_RETURN_BLOCK = 0.7       # 쓴 뒤 이 시간 동안은 반대 방향 쓸기 무시 (손이 제자리로 돌아오는 동작)
SWIPE_RETURN_STRICT = 1.6      # 이 시간까지는 반대 방향이 더 크고 빠를 때만 인정
SWIPE_RETURN_FACTOR = 1.6      # ...그때 요구하는 거리/속도 배수
SWIPE_FIST_BLOCK = 0.25        # 주먹이 이 시간 이상 유지되면 쓸기 무시

THUMB_HOLD_SEC = 0.4           # 엄지를 한 방향으로 이만큼 유지하면 이동
THUMB_REPEAT_SEC = 0.7         # 계속 유지하면 이 간격으로 반복 이동
THUMB_GRACE = 0.15             # 엄지 인식이 이 시간(초) 이내로 잠깐 끊기는 건 무시
THUMB_SELECT_BLOCK = 0.5       # 엄지 제스처 직후에는 이 시간 동안 주먹 선택(held)을 세지 않음
READY_RELEASE_SEC = 0.1        # 주먹이 아닌 상태가 이만큼 이어져야 다음 주먹을 센다 (이전 화면의 주먹으로 선택되는 것 방지)
FIST_GRACE = 0.25              # 주먹 인식이 이 시간(초) 이내로 잠깐 끊기거나 흔들려도 유지 시간을 이어서 센다
THUMB_BACK_SEC = 0.8           # 엄지를 아래로 이만큼 유지하면 뒤로가기 (메뉴)
PLAY_BACK_SEC = 1.0            # 게임 플레이 중에는 실수로 나가지 않도록 조금 더 길게
PLAY_BACK_GRACE = 0.25         # 엄지 아래 인식이 이 시간(초) 이내로 끊기는 건 무시


class MenuGestures:
    def __init__(self, require_open=True):
        """require_open=True: 주먹이 아닌 상태를 한 번 거치기 전까지는 주먹을 무시 (이전 화면의 주먹으로 선택되는 것 방지)."""
        self.require_open = require_open
        self.reset()

    def reset(self):
        self.ready = not self.require_open
        self.not_fist_since = None
        self.fist_since = {}
        self.fist_last = {}                    # 손별로 마지막으로 '유효한 주먹'이었던 시각
        self.history = {label: deque() for label in HAND_LABELS}
        self.swipe_ready_at = 0.0
        self.swipe_armed = {label: True for label in HAND_LABELS}
        self.vx_smooth = {label: 0.0 for label in HAND_LABELS}
        self.fist_run = {label: None for label in HAND_LABELS}
        self.last_swipe = ('-', -1e9)
        self.thumb_dir = {label: None for label in HAND_LABELS}
        self.thumb_since = {label: 0.0 for label in HAND_LABELS}
        self.thumb_seen = {label: -1e9 for label in HAND_LABELS}
        self.select_block_until = 0.0
        self.back_latched = False
        self.back = False                      # 이번 update()에서 뒤로가기가 인정됐는지
        self.back_progress = 0.0               # 0~1 (엄지 아래를 유지하는 정도)

    def update(self, hands, now):
        """Return (swipe, held): swipe is -1/0/+1, held is how long a fist has been held (seconds)."""
        # 이전 화면에서 쥐고 있던 주먹으로 바로 선택되지 않게, 주먹이 아닌 상태(펼친 손 / 엄지 제스처 / 손이 안 보임)가
        # READY_RELEASE_SEC 동안 이어진 뒤에야 주먹을 센다. (엄지 아래로 뒤로가기한 직후에도 열린 손을 먼저 보일 필요 없음)
        if not self.ready:
            if any(hand['shape'] == 'FIST' for hand in hands):
                self.not_fist_since = None
            elif self.not_fist_since is None:
                self.not_fist_since = now
            elif now - self.not_fist_since >= READY_RELEASE_SEC:
                self.ready = True

        swipe = 0
        self.back = False
        back_progress = 0.0
        seen = set()
        fists = {}

        for hand in hands:
            label = hand['label']
            if label not in HAND_LABELS:
                continue
            seen.add(label)
            cx, cy = hand['center']
            shape = hand['shape']
            history = self.history[label]
            history.append((now, cx, cy))
            while history and now - history[0][0] > SWIPE_WINDOW:
                history.popleft()

            # 엄지 제스처 (주먹 + 엄지)
            thumb = hand.get('thumb')
            if thumb:
                self.thumb_seen[label] = now
                self.select_block_until = now + THUMB_SELECT_BLOCK
                if self.thumb_dir[label] != thumb:
                    self.thumb_dir[label], self.thumb_since[label] = thumb, now
            elif self.thumb_dir[label] is not None and now - self.thumb_seen[label] > THUMB_GRACE:
                self.thumb_dir[label] = None
            direction_now = self.thumb_dir[label]
            thumb_active = direction_now is not None
            if direction_now == 'DOWN':
                progress = max(0.0, min(1.0, (now - self.thumb_since[label]) / THUMB_BACK_SEC))
                back_progress = max(back_progress, progress)
                if progress >= 1.0 and not self.back_latched:
                    self.back_latched = True
                    self.back = True
            elif thumb_active:
                if now - self.thumb_since[label] >= THUMB_HOLD_SEC:
                    swipe = swipe or (1 if direction_now == 'RIGHT' else -1)
                    self.thumb_since[label] = now + THUMB_REPEAT_SEC - THUMB_HOLD_SEC

            # 주먹 유지 (엄지 제스처 중이거나 직후에는 세지 않음). 한두 프레임 흔들려도 FIST_GRACE 안이면 이어서 센다.
            blocked = thumb_active or shape == 'THUMB' or now < self.select_block_until
            if shape == 'FIST' and self.ready and not blocked:
                fists[label] = self.fist_since.get(label, now)
                self.fist_last[label] = now
            elif label in self.fist_since and not blocked and now - self.fist_last.get(label, -1e9) <= FIST_GRACE:
                fists[label] = self.fist_since[label]

            # 열린 손 쓸기
            if shape == 'FIST':
                if self.fist_run[label] is None:
                    self.fist_run[label] = now
            else:
                self.fist_run[label] = None
            fist_blocked = self.fist_run[label] is not None and now - self.fist_run[label] >= SWIPE_FIST_BLOCK

            if len(history) >= 2:
                (t_a, x_a, _), (t_b, x_b, _) = history[-2], history[-1]
                vx = (x_b - x_a) / max(t_b - t_a, 1 / 120)
                self.vx_smooth[label] = 0.5 * self.vx_smooth[label] + 0.5 * vx
            if not self.swipe_armed[label] and now >= self.swipe_ready_at and (
                    abs(self.vx_smooth[label]) < SWIPE_REARM_SPEED
                    or now >= self.swipe_ready_at + SWIPE_REARM_TIMEOUT):
                self.swipe_armed[label] = True
                history.clear()                # 방금 쓴 동작이 다시 쓸기로 잡히지 않게 새로 기록
                history.append((now, cx, cy))

            if ENABLE_OPEN_SWIPE and not thumb_active and len(history) >= 2:
                direction = self._swipe_direction(label, history, cx, cy, now, fist_blocked)
                if direction:
                    swipe = swipe or (1 if direction == 'RIGHT' else -1)

        # 화면에서 사라진 손은 기록 초기화 (다시 나타날 때 순간이동을 쓸기로 오인하지 않게)
        for label in HAND_LABELS:
            if label not in seen:
                # 손이 잠깐 안 보이는 건 FIST_GRACE 동안 봐준다
                if label in self.fist_since and now - self.fist_last.get(label, -1e9) <= FIST_GRACE:
                    fists[label] = self.fist_since[label]
                self.history[label].clear()
                self.vx_smooth[label] = 0.0
                self.thumb_dir[label] = None
                self.fist_run[label] = None
                self.swipe_armed[label] = True
        self.fist_since = fists
        if not any(d == 'DOWN' for d in self.thumb_dir.values()):
            self.back_latched = False
        self.back_progress = back_progress

        held = max((now - start for start in self.fist_since.values()), default=0)
        return swipe, held

    def _swipe_direction(self, label, history, cx, cy, now, fist_blocked):
        """열린 손 쓸기: 'LEFT' / 'RIGHT' 또는 None."""
        # 같은 x가 여러 개면(멈춰 있던 구간) 가장 최근 것을 '출발점'으로 본다 -> 속도가 과소평가되지 않음
        i_min = min(range(len(history)), key=lambda k: (history[k][1], -k))
        i_max = max(range(len(history)), key=lambda k: (history[k][1], k))
        dx_right, dx_left = cx - history[i_min][1], history[i_max][1] - cx
        if dx_right >= dx_left:
            direction, start, dx = 'RIGHT', i_min, dx_right
        else:
            direction, start, dx = 'LEFT', i_max, dx_left
        speed = dx / max(now - history[start][0], 1 / 60)
        drift = abs(cy - history[start][2])

        last_direction, last_time = self.last_swipe
        opposite = last_direction in ('LEFT', 'RIGHT') and direction != last_direction
        since = now - last_time
        need_px, need_speed = SWIPE_MIN_PX, SWIPE_MIN_SPEED
        if opposite and since < SWIPE_RETURN_STRICT:
            need_px, need_speed = SWIPE_MIN_PX * SWIPE_RETURN_FACTOR, SWIPE_MIN_SPEED * SWIPE_RETURN_FACTOR
        if (opposite and since < SWIPE_RETURN_BLOCK) or now < self.swipe_ready_at \
                or not self.swipe_armed[label] or fist_blocked:
            return None
        if dx < need_px or speed < need_speed or drift > SWIPE_MAX_DRIFT * dx:
            return None
        self.swipe_ready_at = now + SWIPE_COOLDOWN
        self.swipe_armed[label] = False
        self.last_swipe = (direction, now)
        history.clear()
        return direction


class ResultFist:
    """Count a new fist only after seeing that hand open on the score screen."""

    def __init__(self):
        self.open_since = {}
        self.armed = set()
        self.fist_since = {}
        self.progress = 0.

    def update(self, hands, now):
        self.progress = 0.
        visible = {hand.get('label'): hand for hand in hands}
        for label in HAND_LABELS:
            hand = visible.get(label)
            if not hand or hand.get('thumb'):
                self.armed.discard(label)
                self.open_since.pop(label, None)
                self.fist_since.pop(label, None)
            elif hand['shape'] == 'OPEN':
                self.fist_since.pop(label, None)
                if now - self.open_since.setdefault(label, now) >= READY_RELEASE_SEC:
                    self.armed.add(label)
            elif hand['shape'] == 'FIST':
                self.open_since.pop(label, None)
                if label in self.armed:
                    held = now - self.fist_since.setdefault(label, now)
                    self.progress = max(self.progress, min(1., held / FIST_CONFIRM_SECONDS))
        return self.progress >= 1.


class BackHold:
    """게임 플레이 중 뒤로가기: 엄지 아래(hand['thumb'] == 'DOWN')를 PLAY_BACK_SEC 동안 유지하면 True.
    한 번 True가 된 뒤에는 엄지를 거둘 때까지 다시 True가 되지 않는다."""

    def __init__(self, seconds=PLAY_BACK_SEC, grace=PLAY_BACK_GRACE, *, latched=False):
        self.seconds, self.grace = seconds, grace
        self.since = None
        self.last_seen = -1e9
        self.fired = latched
        self.progress = 0.0

    def update(self, hands, now):
        if any(hand.get('thumb') == 'DOWN' for hand in hands):
            self.last_seen = now
            if self.since is None:
                self.since = now
        elif self.since is not None and now - self.last_seen > self.grace:
            self.since, self.fired = None, False
        if self.since is None or self.fired:
            self.progress = 0.0
            return False
        self.progress = min(1.0, (now - self.since) / self.seconds)
        if self.progress >= 1.0:
            self.fired = True
            return True
        return False
