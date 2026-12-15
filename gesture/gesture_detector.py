"""Camera coordinates use a mirrored 640 x 480 frame.

판정 방식 (판정선 없음, 레인 기준):
- HIT : 펼친 손의 일반 하강, 짧고 빠른 하강, 정지 직후의 연속 하강을 감지한다.
        친 뒤엔 느려지거나 올라가거나 REARM_TIME이 지나면 다시 칠 수 있다.
- HOLD: 주먹을 쥔 채 어느 높이에서든 한 레인 안에 있으면 그 레인의 HOLD (펼침 -> 주먹으로 바뀐 순간 시작).
        HOLD 영역(예전 FIST_ZONE_TOP)은 없음.
- 같은 레인은 손이 달라도 LANE_MIN_INTERVAL 안에 두 번 세지 않음.
- 빠르게 내려가다 카메라 밖으로 나가 끊겨도, 이미 충분히 내려가던 중이었다면 직전 레인으로 HIT.
"""
# ---- HIT 판정 설정 (모두 시간 기준이라 fps와 무관) ----
# 속도는 "최근 SPEED_WINDOW초 동안 가장 높았던 지점에서 지금까지 내려온 거리 / 걸린 시간"으로 잰다.
# 한 프레임이 튀거나(떨림) 중간에 한두 프레임 올라가도 판정이 끊기지 않는다.
HIT_SPEED = 230             # px/s: 이 속도 이상으로 내려가면 HIT. 낮출수록 쉽게, 올릴수록 확실한 스윙만 인정 (예전 300)
MIN_STROKE_PX = 16          # 창 안에서 이만큼 이상 내려가야 HIT (손 떨림 오입력 방지, 예전 25)
SPEED_WINDOW = 0.18         # 초: 속도를 재는 시간 창
FAST_WINDOW = .080          # 정지 직후 짧은 내려치기를 검사할 최대 시간(초)
FAST_SPEED = 420            # px/s
FAST_SINGLE_PX = 24         # 한 구간만으로 판정할 때는 더 큰 이동을 요구
FAST_STEP_PX = 4            # 두 구간으로 판정할 때는 각각 아래로 이동해야 함
STROKE_WINDOW = .12         # 정지 시간을 제외한 연속 하강 구간
STROKE_MIN_PX = 24
TRACKING_GAP = .09          # 같은 손과 레인에서 짧은 추적 누락만 연결
REARM_SPEED = 150           # 한 번 친 뒤, 속도가 이 값 아래로 떨어지면 다시 칠 수 있음
REARM_RISE_PX = 18          # 내려친 최저점에서 이만큼 올리면 다음 타격을 준비
REARM_TIME = 0.35           # 또는 친 뒤 이 시간(초)이 지나면 다시 칠 수 있음 (연타 중 막히는 것 방지)
LANE_MIN_INTERVAL = 0.15    # 같은 레인의 HIT 사이 최소 간격(초). 손이 달라도 적용
STRIKE_MIN_Y = 0            # 0이면 높이 제한 없음. 화면 위쪽에서의 큰 동작을 무시하려면 예: 120
HOLD_MIN_Y = 0              # 0이면 높이 제한 없음. 화면 위쪽에서 주먹을 쥐어도 HOLD가 되는 게 거슬리면 예: 150
HOLD_LANE_MARGIN = 24       # 이미 잡은 롱노트에만 허용하는 좌우 흔들림(px)
HAND_LOST_HIT = True        # 빠르게 내려가다 카메라 밖으로 나가 끊긴 경우도 HIT로 인정
LOST_STRIKE_SPEED = 170     # 끊기기 직전 속도(px/s)가 이 이상이고
LOST_MIN_STROKE_PX = 12     # 이만큼은 내려온 상태였고
LOST_MIN_Y = 180            # 끊기기 직전 위치가 이 값보다 아래였을 때

# True로 바꾸면 콘솔에 판정 상태가 출력된다
DEBUG_GESTURE = False
if DEBUG_GESTURE:
    print(f'[gesture] 로드됨 (레인 속도 판정) HIT_SPEED={HIT_SPEED} stroke>={MIN_STROKE_PX}px window={SPEED_WINDOW}s')

# HIT(tap)가 인정될 때마다 tap_listener(lane, timestamp)를 호출한다.
# 화면 쪽(PadEffects)이 이걸 등록해서, 노트가 있든 없든 손동작이 감지되면 해당 레인 패드를 켠다.
tap_listener = None


def lane_of(x):
    return min(3, max(0, int(x // 160)))


class GestureDetector:
    """손 하나의 내려치기(HIT) 판정."""

    def __init__(self, hit_speed=None):
        self.hit_speed = HIT_SPEED if hit_speed is None else hit_speed
        self.armed = True           # 지금 HIT를 칠 수 있는 상태인지
        self.hist = []              # 최근 (시각, y) 기록
        self.vy = 0.                # 창 안 최고점 대비 하강 속도(px/s)
        self.bottom_y = None        # HIT 이후 손이 가장 많이 내려온 위치
        self.hit_t = -1e9
        self.last = None            # (레인, y, 속도, 내려온 거리): 인식이 끊길 때 사용

    @property
    def ready(self):
        """지금 HIT를 칠 수 있는 상태인지 (화면의 READY 표시용)."""
        return self.armed

    def _fast_strike(self):
        """Check the last one or two camera intervals without averaging in a pause."""
        now, y = self.hist[-1]
        for steps in (1, 2):
            if len(self.hist) <= steps:
                break
            start, start_y = self.hist[-1 - steps]
            elapsed = now - start
            if elapsed > FAST_WINDOW + 1e-9:
                break
            distance = y - start_y
            if distance < MIN_STROKE_PX or distance + 1e-6 < FAST_SPEED * elapsed:
                continue
            if steps == 1:
                if distance >= FAST_SINGLE_PX:
                    return True
            elif start_y + FAST_STEP_PX <= self.hist[-2][1] <= y - FAST_STEP_PX:
                return True
        return False

    def _continuous_strike(self):
        """Ignore a preceding pause only for a sustained downward movement."""
        now, y = self.hist[-1]
        for steps in range(1, len(self.hist)):
            start, start_y = self.hist[-1 - steps]
            elapsed = now - start
            if elapsed > STROKE_WINDOW + 1e-9 or self.hist[-steps][1] <= start_y:
                break
            if steps >= 3 and y - start_y >= max(STROKE_MIN_PX, self.hit_speed * elapsed):
                return True
        return False

    def update(self, point, timestamp, locked=False):
        if point is None or locked:
            self.__init__(self.hit_speed)
            return None
        x, y = point

        # The renderer can read the same tracked frame several times.
        if self.hist and timestamp <= self.hist[-1][0]:
            return None
        if self.bottom_y is not None:
            self.bottom_y = max(self.bottom_y, y)
            if self.bottom_y - y >= REARM_RISE_PX:
                # Never reuse the preceding downstroke while the hand rises.
                self.hist.clear()
                self.armed = True
                self.bottom_y = None
        self.hist.append((timestamp, y))
        while len(self.hist) > 1 and timestamp - self.hist[0][0] > SPEED_WINDOW:
            self.hist.pop(0)

        # 창 안에서 가장 높았던(y가 가장 작은) 지점에서 지금까지 내려온 거리와 속도
        top_t, top_y = min(self.hist, key=lambda p: p[1])
        travel = y - top_y
        elapsed = max(timestamp - top_t, 1 / 60)
        self.vy = travel / elapsed if travel > 0 else 0.
        normal = self.vy >= self.hit_speed and travel >= MIN_STROKE_PX
        fast = self._fast_strike() or self._continuous_strike()

        # 다시 칠 수 있는 조건: 느려졌거나 / 위로 올라갔거나 / 시간이 지났거나
        if not self.armed:
            if (self.vy < REARM_SPEED and not fast) or timestamp - self.hit_t >= REARM_TIME:
                self.armed = True
                self.bottom_y = None

        event = None
        if self.armed and (normal or fast) and y >= STRIKE_MIN_Y:
            self.armed = False
            self.bottom_y, self.hit_t = y, timestamp
            event = lane_of(x)

        self.last = (lane_of(x), y, self.vy, travel)
        if DEBUG_GESTURE and (self.vy > 80 or event is not None):
            print(f'[gesture] y={y:.0f} vy={self.vy:.0f}px/s travel={travel:.0f}px armed={self.armed} '
                  f'-> {"HIT lane %d" % event if event is not None else "-"}')
        return event

    def lost(self):
        """손이 더 이상 관측되지 않을 때 호출. 빠르게 내려가다 카메라 밖으로 나가 끊겼다면
        직전 레인을 돌려준다 (실제로 HIT로 인정할지는 HandMotionDetector가 레인 간격까지 보고 정함)."""
        last, self.last = self.last, None
        if not HAND_LOST_HIT or last is None or not self.armed:
            return None
        lane, y, vy, travel = last
        if vy >= LOST_STRIKE_SPEED and travel >= LOST_MIN_STROKE_PX and y >= LOST_MIN_Y:
            return lane
        return None


def hand_lane(center, *, holding_lane=None):
    """손이 화면 안에 있으면 그 손이 있는 레인(0~3), 아니면 None. (높이 제한은 HOLD_MIN_Y)"""
    x, y = center
    if 0 <= x < 640 and max(0, HOLD_MIN_Y) <= y < 480:
        if holding_lane is not None:
            offset = x - holding_lane * 160
            if -HOLD_LANE_MARGIN <= offset < 160 + HOLD_LANE_MARGIN:
                return holding_lane
        return int(x // 160)
    return None


class HandMotionDetector:
    def __init__(self):
        self.open_hands = {}
        self.missing = {}
        self.lane_last = [-1e9] * 4             # 레인별 마지막 HIT 시각 (손이 달라도 공유)

    def _accept(self, lane, timestamp):
        """레인별 간격 검사. 통과하면 이 레인의 마지막 HIT 시각을 갱신하고 화면 쪽에 알린다."""
        if timestamp - self.lane_last[lane] < LANE_MIN_INTERVAL - 1e-9:
            return False
        self.lane_last[lane] = timestamp
        if tap_listener is not None:
            tap_listener(lane, timestamp)
        return True

    def update(self, hands, timestamp, *, holding_hand=None, holding_lane=None):
        actions = []
        seen = {hand['label'] for hand in hands}
        # 방금 화면에서 사라진 손: 빠르게 내려가던 중이었다면 HIT로 인정
        for label, strike in self.open_hands.items():
            if label not in seen:
                previous_lane = strike.last[0]
                lane = strike.lost()
                if lane is None and label != holding_hand:
                    self.missing[label] = (previous_lane, strike)
                if lane is not None and self._accept(lane, strike.hist[-1][0]):
                    actions.append(('tap', lane, label))
                    outcome = f'HIT lane {lane} (끊김 보정)'
                else:
                    outcome = '입력 없음'
                if DEBUG_GESTURE:
                    print(f'[gesture] {label} 손이 화면에서 사라짐 -> {outcome}')
        open_hands = {}
        held_fists = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            point = hand['center']
            captured_at = hand.get('captured_at', timestamp)
            missing = self.missing.pop(label, None)
            # A misread holding hand must not consume the free hand's lane cooldown.
            if shape == 'OPEN' and label != holding_hand:
                strike = self.open_hands.get(label)
                if missing is not None:
                    previous_lane, previous = missing
                    gap = captured_at - previous.hist[-1][0]
                    if 0 < gap <= TRACKING_GAP and hand_lane(point) == previous_lane:
                        strike = previous
                if strike is None:
                    strike = GestureDetector()
                open_hands[label] = strike
                lane = strike.update(point, captured_at)
                if lane is not None and self._accept(lane, captured_at):
                    actions.append(('tap', lane, label))
            elif shape == 'FIST':
                lane = hand_lane(point, holding_lane=holding_lane if label == holding_hand else None)
                if lane is not None:
                    held_fists[label] = lane
                    if label != holding_hand and label in self.open_hands:
                        actions.append(('hold', lane, label))
            if DEBUG_GESTURE and shape != 'OPEN':
                print(f"[gesture] {label} 모양={shape} (OPEN이 아니면 내려치기 판정을 하지 않음)")
        self.open_hands = open_hands
        return actions, held_fists
