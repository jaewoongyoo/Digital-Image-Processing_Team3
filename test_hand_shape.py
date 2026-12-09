"""Camera coordinates use a mirrored 640 x 480 frame.

test_hand_shape.py의 판정을 그대로 옮긴 버전 (게임이 쓰는 GestureDetector / HandMotionDetector 구조 유지):
- 위치 기반: 손바닥 기준점(HAND_REF_MODE)이 판정선(HIT_TRIGGER_Y)을 '넘어 들어오는' 순간 HIT
  (이전 프레임과의 연속 통과, 최소 속도, 준비선 위 선행 조건이 필요 없음)
- 다른 레인 패드로 옮겨가도 HIT, 판정선 위로 REARM_MARGIN 이상 올라가면 같은 레인도 다시 HIT
- 아주 빠르면 선을 넘기 전에 미리 HIT(HAND_PREDICT), 카메라 밖으로 나가 끊기면 직전 값으로 HIT(HAND_LOST_HIT)
- 같은 손은 HIT_MIN_INTERVAL 안에 중복 HIT 없음
"""
from settings import FIST_ZONE_TOP, HIT_Y

# ---- 판정 설정 (test_hand_shape.py와 같은 이름/의미) ----
HAND_REF_MODE = 'lowest'        # 'knuckle'(9번, 기존) / 'lowest' / 'palm_center' / 'wrist'
HIT_TRIGGER_Y = HIT_Y - 50      # 판정선. 일찍 치고 싶으면 값을 줄이고, 늦추려면 키움
                                # (test_hand_shape.py는 HIT_Y - 85 / REARM_MARGIN 40. 아래 REARM_MARGIN 설명 참고)
REARM_MARGIN = 15               # 판정선보다 이만큼 위로 올라가야 같은 레인을 다시 칠 수 있음
                                # (로그상 손 아랫점이 평소 380~430이라 40이면 매번 너무 높이 올려야 해서 15로 둠)
MIN_HIT_SPEED = 0               # 0이면 속도 조건 없음(test_hand_shape.py와 동일). 오작동이 많으면 200 정도로
HAND_PREDICT = True
FAST_STRIKE_SPEED = 600         # px/s 이상으로 빠르게 내려오면 '곧 넘을 것'으로 보고 미리 판정
STRIKE_LOOKAHEAD = .07          # 예측에 쓰는 시간(초)
HAND_LOST_HIT = True
LOST_STRIKE_SPEED = 400         # 인식이 끊기기 직전 속도(px/s)가 이 이상이면 HIT로 인정
LOST_STRIKE_MARGIN = 100        # ...그리고 (판정선 - 이 값)보다 아래까지 내려와 있었어야 함
HIT_MIN_INTERVAL = 0.2          # 같은 손의 HIT 사이 최소 간격(초)
REQUIRE_RAISE_FIRST = False     # True: 손이 화면에 새로 나타났거나 주먹/UNKNOWN에서 돌아온 직후엔,
                                #       판정선 위로 한 번 올라간 뒤에만 HIT (낮은 위치에서 나타날 때 오입력 방지)
                                # False: test_hand_shape.py와 동일 (나타나자마자 판정선 아래면 HIT)
PALM_POINTS = (0, 5, 9, 13, 17)  # 손목 + 손가락 뿌리

# True로 바꾸면 콘솔에 판정 상태가 출력된다
DEBUG_GESTURE = False
if DEBUG_GESTURE:
    print(f'[gesture] v3 로드됨 ref={HAND_REF_MODE} line={HIT_TRIGGER_Y} rearm={REARM_MARGIN} '
          f'predict={HAND_PREDICT} min_speed={MIN_HIT_SPEED}')


def lane_of(x):
    return min(3, max(0, int(x // 160)))


def reference_point(hand):
    """(x, y): x는 레인 결정용, y는 HAND_REF_MODE에 따른 손바닥 기준점.

    랜드마크가 없으면 손 중심으로 대체한다 (기존 동작).
    """
    x, y = hand['center']
    points = hand.get('landmarks')
    if HAND_REF_MODE == 'knuckle' or not points or len(points) < 21:
        return x, y
    if HAND_REF_MODE == 'wrist':
        return x, points[0][1]
    ys = [points[index][1] for index in PALM_POINTS]
    if HAND_REF_MODE == 'palm_center':
        return x, sum(ys) / len(ys)
    return x, max(ys)


class GestureDetector:
    """손 하나의 HIT 판정. test_hand_shape.py의 HandShapeTracker 판정 부분과 같은 규칙."""

    def __init__(self, hit_y=None, min_speed=MIN_HIT_SPEED):
        self.hit_y = HIT_TRIGGER_Y if hit_y is None else hit_y
        self.min_speed = min_speed
        self.pad_lane = None        # 손이 현재 들어가 있는 패드 레인 (판정선 위로 올라가면 None)
        self.prev = None            # (시각, 기준점 y)
        self.vy = 0.                # 아래 방향 속도(px/s), 지수 평활
        self.last_hit_time = -1e9
        self.last = None            # (레인, y, 속도): 인식이 끊길 때 사용
        self.raised = not REQUIRE_RAISE_FIRST   # 판정선 위로 올라간 적이 있는지

    @property
    def ready(self):
        """지금 HIT를 칠 수 있는 상태인지 (화면의 READY 표시용)."""
        return self.pad_lane is None

    def update(self, point, timestamp, locked=False):
        if point is None or locked:
            self.pad_lane, self.prev, self.vy, self.last = None, None, 0., None
            return None
        x, y = point
        lane = lane_of(x)

        # 기준점의 속도 (시간 기준: fps가 달라져도 같은 값)
        if self.prev is None:
            self.vy = 0.
        else:
            dt = max(timestamp - self.prev[0], 1 / 120)
            self.vy = .5 * self.vy + .5 * (y - self.prev[1]) / dt
        self.prev = (timestamp, y)

        in_pad = y >= self.hit_y
        # 빠르게 내려오는 중이면 다음 프레임에 이미 카메라 밖일 수 있으므로 넘을 것을 미리 판정
        will_cross = (HAND_PREDICT and self.vy >= FAST_STRIKE_SPEED
                      and y + self.vy * STRIKE_LOOKAHEAD >= self.hit_y)

        # 판정선 위로 충분히 올라가면 다음에 다시 HIT 가능
        if y < self.hit_y - REARM_MARGIN:
            self.pad_lane = None
            self.raised = True

        event = None
        if ((in_pad or will_cross) and self.raised and self.pad_lane != lane
                and timestamp - self.last_hit_time >= HIT_MIN_INTERVAL
                and (self.min_speed <= 0 or self.vy >= self.min_speed)):
            self.pad_lane = lane
            self.last_hit_time = timestamp
            event = lane

        self.last = (lane, y, self.vy)
        if DEBUG_GESTURE and y >= self.hit_y - 150:   # 판정선 근처에서만 출력
            print(f'[gesture] ref_y={y:.0f} speed={self.vy:.0f}px/s armed={self.pad_lane is None} '
                  f'line={self.hit_y} -> {"HIT lane %d" % event if event is not None else "-"}')
        return event

    def lost(self, timestamp):
        """손이 더 이상 관측되지 않을 때 호출. 빠르게 내려오다 카메라 밖으로 나가 끊겼다면
        직전 레인의 HIT로 인정하고 그 레인을 돌려준다."""
        last, self.last = self.last, None
        if not HAND_LOST_HIT or last is None or self.pad_lane is not None:
            return None
        lane, y, vy = last
        if (vy >= LOST_STRIKE_SPEED and y >= self.hit_y - LOST_STRIKE_MARGIN
                and timestamp - self.last_hit_time >= HIT_MIN_INTERVAL):
            self.last_hit_time = timestamp
            return lane
        return None


def hand_lane(center):
    x, y = center
    if 0 <= x < 640 and FIST_ZONE_TOP <= y < 480:
        return x // 160
    return None


class HandMotionDetector:
    def __init__(self):
        self.open_hands = {}
        self.fist_pad = {}    # 주먹으로 패드 안에 있는 손 -> 레인 (주먹을 펴도 HIT로 치지 않기 위함)
        self.last_hit = {}    # 손 -> 마지막 HIT 시각. 손이 잠깐 사라져도 중복 HIT 간격(HIT_MIN_INTERVAL)을 유지

    def update(self, hands, timestamp):
        actions = []
        seen = {hand['label'] for hand in hands}
        # 방금 화면에서 사라진 손: 빠른 내려치기 도중이었다면 HIT로 인정
        for label, strike in self.open_hands.items():
            if label not in seen:
                lane = strike.lost(timestamp)
                self.last_hit[label] = strike.last_hit_time
                if DEBUG_GESTURE:
                    print(f'[gesture] {label} 손이 화면에서 사라짐 -> '
                          f'{"HIT lane %d (끊김 보정)" % lane if lane is not None else "입력 없음"}')
                if lane is not None:
                    actions.append(('tap', lane, label))
        for label in list(self.fist_pad):
            if label not in seen:
                del self.fist_pad[label]
        open_hands = {}
        held_fists = {}
        for hand in hands:
            label, shape = hand['label'], hand['shape']
            point = hand['center']
            strike_point = reference_point(hand)
            if shape == 'OPEN':
                strike = self.open_hands.get(label)
                if strike is None:
                    strike = GestureDetector()
                    strike.pad_lane = self.fist_pad.pop(label, None)   # 주먹을 막 편 손은 패드 안에서 바로 치지 않음
                    strike.last_hit_time = self.last_hit.get(label, -1e9)
                open_hands[label] = strike
                lane = strike.update(strike_point, timestamp)
                self.last_hit[label] = strike.last_hit_time
                if lane is not None:
                    actions.append(('tap', lane, label))
            elif shape == 'FIST':
                if strike_point[1] >= HIT_TRIGGER_Y:
                    self.fist_pad[label] = lane_of(strike_point[0])
                else:
                    self.fist_pad.pop(label, None)
                lane = hand_lane(point)
                if lane is not None:
                    held_fists[label] = lane
                    if label in self.open_hands:
                        actions.append(('hold', lane, label))
            if DEBUG_GESTURE and shape != 'OPEN':
                print(f"[gesture] {label} 모양={shape} (OPEN이 아니면 내려치기 판정을 하지 않음)")
        self.open_hands = open_hands
        return actions, held_fists