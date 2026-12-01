"""NEON PULSE renderer in the unchanged, mirrored 640x480 game space."""
from math import ceil, cos, pi, sin
import time

import cv2
import numpy as np

from gesture.gesture_detector import hand_lane
from interface.ui_theme import COLORS as C, GESTURE_HELP, LANE_KEYS, NOTE_SPEED
from settings import FIST_ZONE_TOP, HIT_Y, RESET_Y

FONT = cv2.FONT_HERSHEY_SIMPLEX


def ink(frame, label, x, y, scale=.4, color=None, thickness=1, centered=False):
    color = C['text'] if color is None else color
    if centered:
        x -= cv2.getTextSize(str(label), FONT, scale, thickness)[0][0] // 2
    cv2.putText(frame, str(label), (int(x), int(y)), FONT, scale,
                C['background'], thickness + 2, cv2.LINE_AA)
    cv2.putText(frame, str(label), (int(x), int(y)), FONT, scale, color, thickness, cv2.LINE_AA)


def text(frame, label, y, scale=.65):
    ink(frame, label, 15, y, scale)


def rounded_rect(frame, left, top, right, bottom, radius, color, thickness=-1):
    radius = max(1, min(radius, (right - left) // 2, (bottom - top) // 2))
    if thickness < 0:
        cv2.rectangle(frame, (left + radius, top), (right - radius, bottom), color, -1)
        cv2.rectangle(frame, (left, top + radius), (right, bottom - radius), color, -1)
        for x in (left + radius, right - radius):
            for y in (top + radius, bottom - radius):
                cv2.circle(frame, (x, y), radius, color, -1, cv2.LINE_AA)
        return
    cv2.line(frame, (left + radius, top), (right - radius, top), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (left + radius, bottom), (right - radius, bottom), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (left, top + radius), (left, bottom - radius), color, thickness, cv2.LINE_AA)
    cv2.line(frame, (right, top + radius), (right, bottom - radius), color, thickness, cv2.LINE_AA)
    for x, y, start in ((left + radius, top + radius, 180),
                        (right - radius, top + radius, 270),
                        (right - radius, bottom - radius, 0),
                        (left + radius, bottom - radius, 90)):
        cv2.ellipse(frame, (x, y), (radius, radius), 0, start, start + 90,
                    color, thickness, cv2.LINE_AA)


def panel(frame, box, accent=None, opacity=.86):
    left, top, right, bottom = box
    roi = frame[top:bottom + 1, left:right + 1]
    cv2.addWeighted(roi, 1 - opacity, np.full_like(roi, C['panel']), opacity, 0, dst=roi)
    rounded_rect(frame, left, top, right, bottom, 9, accent or C['lane'], 1)
    cv2.line(frame, (left + 12, top), (left + 46, top), accent or C['tap'], 2, cv2.LINE_AA)


def icon(frame, x, y, kind, color):
    if kind == 'down':
        cv2.line(frame, (x, y - 5), (x, y + 4), color, 2, cv2.LINE_AA)
        cv2.polylines(frame, [np.array([(x - 5, y), (x, y + 5), (x + 5, y)])],
                      False, color, 2, cv2.LINE_AA)
    elif kind == 'fist':
        rounded_rect(frame, x - 6, y - 4, x + 6, y + 5, 3, color, 1)
        for dx in (-3, 0, 3):
            cv2.line(frame, (x + dx, y - 5), (x + dx, y - 1), color, 1, cv2.LINE_AA)
    else:
        cv2.polylines(frame, [np.array([(x, y - 5), (x + 5, y), (x, y + 5), (x - 5, y)])],
                      True, color, 1, cv2.LINE_AA)


def draw_note(frame, x, y, kind='tap'):
    color = C[kind]
    for height, intensity in ((30, .08), (22, .14), (15, .22)):
        top, bottom = max(0, y - height), min(frame.shape[0], y - 10)
        if bottom > top:
            roi = frame[top:bottom, x - 43:x + 44]
            cv2.addWeighted(roi, 1 - intensity, np.full_like(roi, color), intensity, 0, dst=roi)
    for spread, intensity in ((7, .12), (4, .24)):
        rounded_rect(frame, x - 52 - spread, y - 10 - spread,
                     x + 52 + spread, y + 10 + spread, 10,
                     tuple(int(v * intensity) for v in color), 2)
    rounded_rect(frame, x - 52, y - 10, x + 52, y + 10, 10, C['background'])
    rounded_rect(frame, x - 52, y - 10, x + 52, y + 10, 10, color, 2)
    cv2.line(frame, (x - 37, y - 6), (x + 37, y - 6), C['text'], 1, cv2.LINE_AA)
    icon(frame, x, y + 1, GESTURE_HELP[kind]['icon_type'], color)


def draw_hold_tail(frame, x, top, bottom, timestamp=0):
    top, bottom = max(74, top), min(HIT_Y, bottom)
    if bottom <= top:
        return
    roi = frame[top:bottom + 1, x - 17:x + 18]
    cv2.addWeighted(roi, .45, np.full_like(roi, C['tail']), .55, 0, dst=roi)
    for dx in (-17, 17):
        cv2.line(frame, (x + dx, top), (x + dx, bottom), C['tail'], 1, cv2.LINE_AA)
    cv2.line(frame, (x, top), (x, bottom), C['text'], 1, cv2.LINE_AA)
    for y in range(top + int(timestamp * 75) % 24, bottom, 24):
        cv2.line(frame, (x - 10, y), (x + 10, y), C['tail'], 2, cv2.LINE_AA)


class PadEffects:
    """Presentation state observes results without changing game judgement."""
    def __init__(self):
        self.clear()

    def trigger(self, lane, timestamp):
        self.strikes[lane] = timestamp

    def clear(self):
        self.strikes = [-float('inf')] * 4
        self.game = None
        self.last_sequence = 0
        self.score = self.combo = self.score_delta = 0
        self.verdict = None
        self.verdict_at = self.combo_at = -float('inf')
        self.bursts = []

    def strengths(self, timestamp, held_lanes=()):
        return [max(1.0 if lane in held_lanes else 0.0,
                    max(0.0, 1.0 - (timestamp - strike) / .3))
                for lane, strike in enumerate(self.strikes)]

    def observe(self, game, timestamp):
        if self.game is not game:
            strikes = self.strikes[:]
            self.clear()
            self.strikes = strikes
            self.game = game
        events = [event for event in game.judgements if event['sequence'] > self.last_sequence]
        for event in events:
            self.verdict, self.verdict_at = event['grade'], timestamp
            self.score_delta = event['points']
            kind = 'MISS' if event['grade'] == 'MISS' else event['kind']
            self.bursts.append((timestamp, event['lanes'], kind, event['grade']))
            for lane in event['lanes']:
                if kind == 'MISS':
                    self.strikes[lane] = -float('inf')
                else:
                    self.trigger(lane, timestamp)
            self.last_sequence = event['sequence']
        if game.combo > self.combo:
            self.combo_at = timestamp
        self.bursts = [event for event in self.bursts if timestamp - event[0] < .32][-24:]
        self.score, self.combo = game.score, game.combo


def draw_receptors(frame, active_lane, strengths=None, *, held_lanes=(), timestamp=0,
                   effects=None, draw_base=True, draw_bursts=True):
    strengths = strengths if strengths is not None else [0.] * 4
    for lane in (range(4) if draw_base else ()):
        x = lane * 160 + 80
        holding = lane == active_lane and lane in held_lanes
        color = C['hold'] if holding else C['tap']
        if effects and not holding:
            for start, lanes, kind, grade in reversed(effects.bursts):
                if lane in lanes and timestamp - start < .3:
                    color = C[kind]
                    break
        strength = strengths[lane]
        if strength > 0:
            for radius in (22, 27, 32):
                cv2.ellipse(frame, (x, HIT_Y), (60 + radius // 3, radius), 0, 0, 360,
                            tuple(int(v * strength * .16) for v in color), 2, cv2.LINE_AA)
        surface = tuple(int(v * (.09 + .48 * strength)) for v in color)
        rounded_rect(frame, x - 60, HIT_Y - 18, x + 60, HIT_Y + 18, 17, surface)
        rounded_rect(frame, x - 60, HIT_Y - 18, x + 60, HIT_Y + 18, 17,
                     color if strength > .05 else C['lane'], 2)
        rounded_rect(frame, x - 55, HIT_Y - 13, x + 55, HIT_Y + 13, 12,
                     tuple(int(v * (.25 + strength * .65)) for v in color), 1)
        ink(frame, f'{lane + 1:02}', x, HIT_Y + 9, .32,
            C['text'] if strength > .05 else C['muted'], centered=True)
    if effects is None or not draw_bursts:
        return
    for start, lanes, kind, grade in effects.bursts:
        age = timestamp - start
        strength = max(0., 1 - age / .32)
        color = tuple(int(v * strength) for v in C[kind])
        if kind == 'chord':
            cv2.line(frame, (lanes[0] * 160 + 80, HIT_Y),
                     (lanes[1] * 160 + 80, HIT_Y), color, 1, cv2.LINE_AA)
        for lane in lanes:
            x = lane * 160 + 80
            cv2.ellipse(frame, (x, HIT_Y), (int(38 + age * 80), int(12 + age * 40)),
                        0, 0, 360, color, 1, cv2.LINE_AA)
            if kind == 'MISS':
                continue
            particles = 6 if grade == 'GOOD' else 10
            for index in range(particles):
                angle = pi + index * pi / (particles - 1)
                distance = 18 + age * (65 + index % 3 * 15)
                cv2.circle(frame, (int(x + cos(angle) * distance), int(HIT_Y + sin(angle) * distance)),
                           1, color, -1, cv2.LINE_AA)


def draw_hands(frame, hands, ready_hands):
    for hand in hands:
        x, y = map(int, hand['center'])
        label, shape = hand['label'], hand['shape']
        color = C.get(label, C['text'])
        cv2.circle(frame, (x, y), 11, C['background'], 4, cv2.LINE_AA)
        if shape == 'FIST':
            cv2.circle(frame, (x, y), 7, color, -1, cv2.LINE_AA)
        else:
            cv2.ellipse(frame, (x, y), (11, 11), 0, 35, 325, color, 2, cv2.LINE_AA)
        ready = label in ready_hands
        if ready:
            cv2.circle(frame, (x, y), 15, C['tap'], 1, cv2.LINE_AA)
        lane = hand_lane((x, y))
        badge = f'{label[:1]} {shape}' + (' READY' if ready else '')
        if lane is not None:
            badge += f' / {lane + 1:02}'
        width = cv2.getTextSize(badge, FONT, .32, 1)[0][0]
        tx = min(max(8, x + 18), 631 - width)
        ink(frame, badge, tx, min(469, max(92, y - 16)), .32, color)


def draw_hud(frame, game, hands, fps, camera_status, effects, stamp):
    panel(frame, (8, 7, 632, 57), opacity=.78)
    ink(frame, 'HAND BEAT', 20, 28, .53)
    online = camera_status == 'live'
    cv2.circle(frame, (22, 44), 3, C['hold'] if online else C['muted'], -1)
    ink(frame, 'CAM ONLINE' if online else 'CAM OFF / KEYBOARD', 31, 48, .26, C['muted'])
    ink(frame, 'COMBO', 320, 20, .27, C['muted'], centered=True)
    pulse = 1 + .15 * max(0, 1 - (stamp - effects.combo_at) / .18) if effects else 1
    ink(frame, f'{game.combo:03}', 320, 45, .67 * pulse, C['tap'], centered=True)
    score_label = f'{game.score:08}'
    width = cv2.getTextSize(score_label, FONT, .56, 1)[0][0]
    ink(frame, score_label, 620 - width, 31, .56)
    if online:
        found = {h['label']: h['shape'] for h in hands}
        status = '   '.join(f'{label[0]} {found.get(label, "--")}' for label in ('Left', 'Right'))
    else:
        status = 'FOCUS: Keyboard input'
    width = cv2.getTextSize(status, FONT, .26, 1)[0][0]
    ink(frame, status, 620 - width, 48, .26, C['muted'])
    ink(frame, 'R RESET / ESC EXIT', 14, 470, .27, C['muted'])
    ink(frame, f'{fps:.0f} FPS', 580, 470, .27, C['muted'])


def draw_overlay(frame, game, now, state, camera_status):
    online = camera_status == 'live'
    if state == 'ready':
        panel(frame, (28, 97, 612, 318), C['tap'], .89)
        ink(frame, 'HAND BEAT', 320, 137, 1.03, C['text'], 2, True)
        ink(frame, 'N E O N   P U L S E', 320, 158, .35, C['tap'], centered=True)
        for index, kind in enumerate(('tap', 'hold', 'chord')):
            x = 127 + index * 193
            data = GESTURE_HELP[kind]
            icon(frame, x, 190, data['icon_type'], C[kind])
            ink(frame, data['display_name'], x, 216, .47, C[kind], centered=True)
            ink(frame, data['help_text'] if online else data['keyboard'], x, 239,
                .28, C['muted'], centered=True)
        panel(frame, (218, 260, 422, 290), C['tap'])
        ink(frame, 'SPACE  /  START', 320, 280, .44, centered=True)
        ink(frame, 'Keep HOLD; use the other hand for HIT.' if online else
            'D / F / J / K  -  click Keyboard input to focus',
            320, 307, .30, C['muted'], centered=True)
    elif state == 'countdown':
        radius = 47 + int(((-now) % 1) * 14)
        cv2.circle(frame, (320, 208), radius, C['lane'], 1, cv2.LINE_AA)
        ink(frame, str(max(1, ceil(-now))), 320, 230, 2.15, C['text'], 3, True)
        ink(frame, 'GET READY', 320, 288, .43, C['tap'], centered=True)
    elif state == 'result':
        panel(frame, (48, 88, 592, 395), C['chord'], .96)
        ink(frame, 'PERFORMANCE REPORT', 320, 119, .61, centered=True)
        ink(frame, 'FINAL SCORE', 194, 151, .30, C['muted'], centered=True)
        ink(frame, 'MAX COMBO', 445, 151, .30, C['muted'], centered=True)
        ink(frame, f'{game.score:08}', 194, 183, .82, C['tap'], centered=True)
        ink(frame, f'{game.max_combo:03}', 445, 183, .82, C['chord'], centered=True)
        cv2.line(frame, (73, 200), (567, 200), C['lane'], 1)
        for index, grade in enumerate(('PERFECT', 'GOOD', 'MISS')):
            y = 230 + index * 33
            ink(frame, grade, 80, y, .40, C[grade])
            ink(frame, str(game.counts[grade]), 231, y, .45)
        for index, kind in enumerate(('tap', 'hold', 'chord')):
            y = 230 + index * 33
            total = sum(n['type'] == kind for n in game.notes)
            ink(frame, 'HIT (TAP)' if kind == 'tap' else kind.upper(), 336, y, .37, C[kind])
            ink(frame, f'{game.success.get(kind, 0)}/{total}', 510, y, .40)
        ink(frame, 'R  /  BACK TO READY', 320, 344, .47, centered=True)
        ink(frame, 'ESC  /  EXIT', 320, 373, .31, C['muted'], centered=True)


def draw(frame, game, now, state, hands, fps, effects=None, held_lanes=(), timestamp=None,
         *, camera_status=None, ready_hands=()):
    stamp = time.monotonic() if timestamp is None else timestamp
    frame = cv2.resize(frame, (640, 480)) if frame.shape[:2] != (480, 640) else frame
    frame = cv2.addWeighted(frame, .45, np.full_like(frame, C['background']), .55, 0)
    hands = hands if camera_status == 'live' else []
    if effects is not None:
        effects.observe(game, stamp)
    for lane in range(4):
        x = lane * 160
        if lane % 2 == 0:
            roi = frame[74:457, x:x + 160]
            cv2.addWeighted(roi, .9, np.full_like(roi, C['panel']), .1, 0, dst=roi)
        cv2.line(frame, (x, 74), (x, 457), C['lane'], 1, cv2.LINE_AA)
        ink(frame, f'{lane + 1:02}', x + 80, 72, .28, C['muted'], centered=True)
        if camera_status != 'live':
            ink(frame, LANE_KEYS[lane], x + 80, 453, .28, C['muted'], centered=True)
    for x in range(0, 640, 16):
        cv2.line(frame, (x, RESET_Y), (x + 7, RESET_Y), C['muted'], 1)
    ink(frame, 'READY', 592, RESET_Y - 6, .25, C['muted'])
    cv2.line(frame, (0, FIST_ZONE_TOP), (639, FIST_ZONE_TOP), C['lane'], 1)
    active_lane = game.active['lane'] if game.active is not None else None
    if active_lane is not None:
        x = active_lane * 160
        tracking = active_lane not in held_lanes
        color = C['tail'] if tracking else C['hold']
        for y in range(FIST_ZONE_TOP, 480, 12 if tracking else 1):
            cv2.line(frame, (x + 2, y), (x + 2, min(y + 5, 479)), color, 1)
            cv2.line(frame, (x + 157, y), (x + 157, min(y + 5, 479)), color, 1)
    strengths = effects.strengths(stamp, held_lanes) if effects else None
    draw_receptors(frame, active_lane, strengths, held_lanes=held_lanes,
                   timestamp=stamp, effects=effects, draw_bursts=False)
    if state == 'playing':
        note_layer = frame.copy()
        for note in game.notes:
            if note['state'] not in ('pending', 'holding'):
                continue
            y = int(HIT_Y - NOTE_SPEED * (note['time'] - now))
            kind = note['type']
            if kind == 'chord':
                if 64 <= y <= 490:
                    first, second = [lane * 160 + 80 for lane in note['lanes']]
                    cv2.line(note_layer, (first, y), (second, y), C['chord'], 4, cv2.LINE_AA)
                    cv2.line(note_layer, (first, y), (second, y), C['text'], 1, cv2.LINE_AA)
                    for x in (first, second):
                        draw_note(note_layer, x, y, kind)
                    if note['id'] in game.pending_chord_ids:
                        ink(note_layer, '1/2', (first + second) // 2, y - 8,
                            .32, C['chord'], centered=True)
                continue
            x = note['lane'] * 160 + 80
            holding = note['state'] == 'holding'
            if holding:
                y = HIT_Y
            if kind == 'hold':
                end_y = int(HIT_Y - NOTE_SPEED * (note['time'] + note['duration'] - now))
                draw_hold_tail(note_layer, x, end_y, y, stamp)
            if not holding and 64 <= y <= 490:
                draw_note(note_layer, x, y, kind)
        frame[74:458] = note_layer[74:458]
    draw_receptors(frame, active_lane, timestamp=stamp, effects=effects, draw_base=False)
    if active_lane is not None:
        tracking = active_lane not in held_lanes
        ink(frame, 'TRACKING...' if tracking else 'HOLDING', active_lane * 160 + 80, 395,
            .30, C['tail'] if tracking else C['hold'], centered=True)
    draw_hud(frame, game, hands, fps, camera_status, effects, stamp)
    if state == 'playing' and effects and stamp - effects.verdict_at < .45:
        age = stamp - effects.verdict_at
        fade = min(1., max(0., (.45 - age) / .15))
        color = tuple(int(v * fade) for v in C.get(effects.verdict, C['text']))
        blocked = {int(h['center'][0] // 160) for h in hands if 355 <= h['center'][1] <= 410}
        blocked.update(lane for n in game.notes
                       if n['state'] == 'pending' and abs(n['time'] - now - .22) < .18
                       for lane in (n['lanes'] if n['type'] == 'chord' else [n['lane']]))
        if active_lane is not None:
            blocked.add(active_lane)
        available = [lane for lane in (1, 2, 0, 3) if lane not in blocked]
        if available:
            x = available[0] * 160 + 80
            ink(frame, effects.verdict, x, 382, .43 + .06 * max(0, 1 - age / .1), color, centered=True)
            if effects.score_delta > 0:
                ink(frame, f'+{effects.score_delta}', x, 400, .30, color, centered=True)
    draw_overlay(frame, game, now, state, camera_status)
    if state != 'result':
        draw_hands(frame, hands, ready_hands)
    return frame
