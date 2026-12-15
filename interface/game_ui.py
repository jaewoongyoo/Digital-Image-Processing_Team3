"""NEON PULSE renderer in the unchanged, mirrored 640x480 game space."""
from math import ceil, cos, pi, sin
import time

import cv2
import numpy as np

from gesture.gesture_detector import hand_lane
from interface.ui_theme import COLORS as C, GESTURE_HELP, LANE_KEYS, NOTE_HORIZON_Y, NOTE_APPROACH_SECONDS
from interface.ui_lighting import combo_rails, combo_sparks, combo_track, glow, portrait_background, stage_trim
from interface.note_motion import note_scale, project_note, project_x
from interface.virtual_hands import draw_virtual_hand
from settings import HIT_Y

FONT = cv2.FONT_HERSHEY_SIMPLEX
JUDGEMENT_SECONDS = .65
HAND_CONNECTIONS = ((0, 1), (1, 2), (2, 3), (3, 4), (0, 5), (5, 6), (6, 7),
                    (7, 8), (5, 9), (9, 10), (10, 11), (11, 12), (9, 13),
                    (13, 14), (14, 15), (15, 16), (13, 17), (0, 17),
                    (17, 18), (18, 19), (19, 20))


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
    accent = accent or C['tap']
    points = np.array([(left + 11, top), (right - 11, top), (right, top + 11),
                       (right, bottom - 11), (right - 11, bottom),
                       (left + 11, bottom), (left, bottom - 11), (left, top + 11)])
    cv2.polylines(frame, [points], True, C['lane'], 1, cv2.LINE_AA)
    cv2.polylines(frame, [points[:3]], False, accent, 1, cv2.LINE_AA)
    cv2.polylines(frame, [points[4:7]], False, accent, 1, cv2.LINE_AA)
    cv2.line(frame, (left + 19, top + 3), (left + 56, top + 3), C['text'], 1, cv2.LINE_AA)
    glow(frame, left + 38, top, 48, 10, accent, .27)
    glow(frame, right - 32, bottom, 40, 8, accent, .22)


def icon(frame, x, y, kind, color, scale=1.):
    def point(dx, dy):
        return (int(x + dx * scale), int(y + dy * scale))

    stroke = 2 if scale >= .7 else 1
    if kind == 'down':
        cv2.line(frame, point(0, -5), point(0, 4), color, stroke, cv2.LINE_AA)
        cv2.polylines(frame, [np.array([point(-5, 0), point(0, 5), point(5, 0)])],
                      False, color, stroke, cv2.LINE_AA)
    elif kind == 'fist':
        left, top = point(-6, -4)
        right, bottom = point(6, 5)
        rounded_rect(frame, left, top, right, bottom, max(1, round(3 * scale)), color, 1)
        for dx in (-3, 0, 3):
            cv2.line(frame, point(dx, -5), point(dx, -1), color, 1, cv2.LINE_AA)
    else:
        cv2.polylines(frame, [np.array([point(0, -5), point(5, 0), point(0, 5), point(-5, 0)])],
                      True, color, 1, cv2.LINE_AA)


def draw_note(frame, x, y, kind='tap', scale=1.):
    color = C[kind]
    size = lambda value: max(1, round(value * scale))
    # Quantize light sprites to keep their cache bounded during continuous scaling.
    light_scale = round(scale * 20) / 20
    glow(frame, x, y, round(69 * light_scale), round(29 * light_scale), color, .60)
    for dx in (-35, 35):
        glow(frame, x + round(dx * scale), y - size(19),
             round(9 * light_scale), round(25 * light_scale), color, .20)
    outer, inner, highlight = size(12.1), size(8.8), size(9.9)
    rounded_rect(frame, x - size(52), y - outer, x + size(52), y + outer, outer,
                 tuple(int(v * .15) for v in color))
    rounded_rect(frame, x - size(52), y - outer, x + size(52), y + outer, outer, color, 2)
    rounded_rect(frame, x - size(47), y - inner, x + size(47), y + inner, inner,
                 tuple(int(v * .38) for v in color), 1)
    cv2.line(frame, (x - size(35), y - highlight), (x + size(35), y - highlight),
             C['text'], 2 if scale >= .7 else 1, cv2.LINE_AA)
    for dx in (-48, 48):
        cv2.line(frame, (x + round(dx * scale), y - size(3)),
                 (x + round(dx * scale), y + size(3)), C['text'], 1, cv2.LINE_AA)
    icon(frame, x, y + 1, GESTURE_HELP[kind]['icon_type'], color, scale)


def draw_hold_tail(frame, x, top, bottom, timestamp=0):
    top, bottom = max(NOTE_HORIZON_Y, top), min(HIT_Y, bottom)
    if bottom <= top:
        return
    top_x, bottom_x = project_x(x, top), project_x(x, bottom)
    glow(frame, bottom_x, bottom, 32, 44, C['tail'], .28)
    widths = [max(2, round(17 * note_scale(y))) for y in (top, bottom)]
    points = np.array([(top_x - widths[0], top), (top_x + widths[0], top),
                       (bottom_x + widths[1], bottom), (bottom_x - widths[1], bottom)])
    left = max(0, min(top_x, bottom_x) - 19)
    right = min(frame.shape[1], max(top_x, bottom_x) + 20)
    roi = frame[top:bottom + 1, left:right]
    energy = roi.copy()
    local = points - np.array([left, top])
    cv2.fillConvexPoly(energy, local, C['tail'], cv2.LINE_AA)
    cv2.addWeighted(roi, .45, energy, .55, 0, dst=roi)
    cv2.polylines(frame, [points], True, C['tail'], 1, cv2.LINE_AA)
    cv2.line(frame, (top_x, top), (bottom_x, bottom), C['tail'], 3, cv2.LINE_AA)
    cv2.line(frame, (top_x, top), (bottom_x, bottom), C['text'], 1, cv2.LINE_AA)
    for y in range(top + int(timestamp * 75) % 24, bottom, 24):
        width = max(2, round(9 * note_scale(y)))
        center = project_x(x, y)
        cv2.polylines(frame, [np.array([(center - width, y - 3), (center, y + 2), (center + width, y - 3)])],
                      False, C['tail'], 1, cv2.LINE_AA)
        cv2.circle(frame, (center + (-width if y % 48 < 24 else width), y), 1, C['text'], -1)


class PadEffects:
    """Presentation state observes results without changing game judgement."""
    COMBO_MILESTONES = (10, 25, 50)

    def __init__(self):
        self.clear()

    def trigger(self, lane, timestamp):
        self.strikes[lane] = timestamp

    def input(self, lane, timestamp):
        """Acknowledge detection independently of note timing and scoring."""
        self.inputs[lane] = timestamp

    def clear(self):
        self.strikes = [-float('inf')] * 4
        self.inputs = [-float('inf')] * 4
        self.game = None
        self.last_sequence = 0
        self.score = self.combo = self.score_delta = 0
        self.verdict = None
        self.verdict_at = self.combo_at = -float('inf')
        self.combo_tier = self.fading_combo_tier = 0
        self.combo_wave_at = self.combo_break_at = -float('inf')
        self.combo_wave_count = 0
        self.bursts = []
        self.popups = []

    def strengths(self, timestamp, held_lanes=(), input_lanes=()):
        # Keep the input flash visible for 60 ms, below the success effect threshold.
        return [max(1.0 if lane in held_lanes else 0.0,
                    .38 if lane in input_lanes else 0.0,
                    .60 * min(1., max(0., (.18 - (timestamp - self.inputs[lane])) / .12)),
                    max(0.0, 1.0 - (timestamp - strike) / .3))
                for lane, strike in enumerate(self.strikes)]

    def observe(self, game, timestamp):
        if self.game is not game:
            strikes = self.strikes[:]
            inputs = self.inputs[:]
            self.clear()
            self.strikes = strikes
            self.inputs = inputs
            self.game = game
        events = [event for event in game.judgements if event['sequence'] > self.last_sequence]
        for event in events:
            self.verdict, self.verdict_at = event['grade'], timestamp
            self.score_delta = event['points']
            self.popups.append((timestamp, event['lanes'], event['grade'], event['points']))
            kind = 'MISS' if event['grade'] == 'MISS' else event['kind']
            combo = event['combo']
            if combo:
                self.combo_at = timestamp
                self.combo_tier = sum(combo >= milestone for milestone in self.COMBO_MILESTONES)
                century = combo % 100 == 0
                if century or combo in self.COMBO_MILESTONES:
                    self.combo_wave_at = timestamp
                    self.combo_wave_count = 4 if century else self.combo_tier
            else:
                if self.combo_tier:
                    self.fading_combo_tier = self.combo_tier
                    self.combo_break_at = timestamp
                self.combo_tier = 0
                self.combo_wave_count = 0
                self.combo_at = self.combo_wave_at = -float('inf')
            self.bursts.append((timestamp, event['lanes'], kind, event['grade']))
            for lane in event['lanes']:
                if kind == 'MISS':
                    self.strikes[lane] = -float('inf')
                else:
                    self.trigger(lane, timestamp)
            self.last_sequence = event['sequence']
        self.bursts = [event for event in self.bursts if timestamp - event[0] < .32][-24:]
        self.popups = [event for event in self.popups if timestamp - event[0] < JUDGEMENT_SECONDS][-24:]
        self.score, self.combo = game.score, game.combo


def draw_judgements(frame, effects, timestamp):
    """Anchor each real result to its lanes; show CHORD points once at midpoint."""
    occupied = set()
    for start, lanes, grade, points in reversed(effects.popups):
        age = timestamp - start
        if not 0 <= age < JUDGEMENT_SECONDS or occupied.intersection(lanes):
            continue
        occupied.update(lanes)
        y = 382 - round(12 * age / JUDGEMENT_SECONDS)
        pad_x = sum(lane * 160 + 80 for lane in lanes) / len(lanes)
        x = project_x(pad_x, y)
        fade = min(1., (JUDGEMENT_SECONDS - age) / .16)
        color = C[grade]
        scale = .64 + .07 * max(0, 1 - age / .12)
        # Blend only the popup area so the outline fades with the letters.
        region = frame[y - 24:y + 24, x - 60:x + 60]
        if fade < 1:
            original = region.copy()
        ink(frame, grade, x, y, scale, color, thickness=2, centered=True)
        if points > 0:
            ink(frame, f'+{points}', x, y + 17, .44, color, centered=True)
        if fade < 1:
            cv2.addWeighted(region, fade, original, 1 - fade, 0, region)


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
        glow(frame, x, HIT_Y, 76, 37, color, .18 + .65 * strength)
        # Holographic orbit above the physical judgement pad.
        for rx, ry in ((55, 11), (46, 7)):
            cv2.ellipse(frame, (x, HIT_Y - 24), (rx, ry), 0, 0, 360,
                        tuple(int(v * (.35 + .65 * strength)) for v in color), 1, cv2.LINE_AA)
        if strength > .65:
            for dx in (-33, -13, 12, 34):
                height = int((20 + (dx + 33) % 23) * strength)
                cv2.line(frame, (x + dx, HIT_Y - 23), (x + dx, HIT_Y - 23 - height),
                         tuple(int(v * strength * .65) for v in color), 1, cv2.LINE_AA)
        if strength > .65:
            for radius in (22, 27, 32):
                cv2.ellipse(frame, (x, HIT_Y), (60 + radius // 3, radius), 0, 0, 360,
                            tuple(int(v * strength * .65) for v in color), 1, cv2.LINE_AA)
        surface = tuple(int(v * (.09 + .48 * strength)) for v in color)
        rounded_rect(frame, x - 60, HIT_Y - 18, x + 60, HIT_Y + 18, 17, surface)
        rounded_rect(frame, x - 60, HIT_Y - 18, x + 60, HIT_Y + 18, 17,
                     color if strength > .05 else C['lane'], 2)
        if strength > .05:
            cv2.line(frame, (x - 37, HIT_Y - 17), (x + 37, HIT_Y - 17),
                         C['text'], 1, cv2.LINE_AA)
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
                px, py = int(x + cos(angle) * distance), int(HIT_Y + sin(angle) * distance)
                cv2.line(frame, (px, py), (int(px - cos(angle) * 5), int(py - sin(angle) * 5)),
                         color, 1, cv2.LINE_AA)
                cv2.circle(frame, (px, py), 1, C['text'], -1, cv2.LINE_AA)


def draw_hands(frame, hands, ready_hands, *, active_hold=None):
    skeleton = frame.copy()
    for hand in hands:
        if hand.get('avatar', False):
            draw_virtual_hand(skeleton, hand)
            continue
        points = hand.get('landmarks', ())
        if len(points) != 21:
            continue
        for first, second in HAND_CONNECTIONS:
            cv2.line(skeleton, points[first], points[second], C['hold'], 1, cv2.LINE_AA)
        for index, point in enumerate(points):
            cv2.circle(skeleton, point, 3 if index in (4, 8, 12, 16, 20) else 2,
                       C['hold'], -1, cv2.LINE_AA)
            cv2.circle(skeleton, point, 1, C['text'], -1, cv2.LINE_AA)
    frame[74:458] = skeleton[74:458]
    for hand in hands:
        x, y = map(int, hand['center'])
        label, shape = hand['label'], hand['shape']
        color = C.get(label, C['text'])
        glow(frame, x, y, 25, 25, color, .22)
        cv2.circle(frame, (x, y), 11, C['background'], 4, cv2.LINE_AA)
        if shape == 'FIST':
            cv2.circle(frame, (x, y), 7, color, -1, cv2.LINE_AA)
        else:
            cv2.ellipse(frame, (x, y), (11, 11), 0, 35, 325, color, 2, cv2.LINE_AA)
        ready = label in ready_hands
        if ready:
            cv2.circle(frame, (x, y), 15, C['tap'], 1, cv2.LINE_AA)
        owner = active_hold is not None and label == active_hold['hand'] and shape == 'FIST'
        lane = hand_lane((x, y), holding_lane=active_hold['lane'] if owner else None)
        badge = f'{label[:1]} {shape}' + (' READY' if ready else '')
        if lane is not None:
            badge += f' / {lane + 1:02}'
        width = cv2.getTextSize(badge, FONT, .32, 1)[0][0]
        tx = min(max(8, x + 18), 631 - width)
        ink(frame, badge, tx, min(469, max(92, y - 16)), .32, color)


def draw_hud(frame, game, hands, fps, camera_status, effects, stamp):
    panel(frame, (8, 7, 232, 57), C['tap'], opacity=.65)
    panel(frame, (259, 4, 381, 59), C['chord'], opacity=.63)
    panel(frame, (408, 7, 632, 57), C['chord'], opacity=.65)
    ink(frame, 'HAND BEAT', 20, 28, .53, C['text'], 2)
    online = camera_status == 'live'
    cv2.circle(frame, (22, 44), 3, C['hold'] if online else C['muted'], -1)
    ink(frame, 'CAM ONLINE' if online else 'CAM OFF / KEYBOARD', 31, 48, .26, C['muted'])
    ink(frame, 'COMBO', 320, 20, .27, C['muted'], centered=True)
    pulse = 1 + .15 * max(0, 1 - (stamp - effects.combo_at) / .18) if effects else 1
    glow(frame, 320, 39, 50, 22, C['chord'], .23)
    ink(frame, f'{game.combo:03}', 320, 46, .72 * pulse, C['text'], 2, centered=True)
    score_label = f'{game.score:08}'
    width = cv2.getTextSize(score_label, FONT, .56, 1)[0][0]
    ink(frame, score_label, 620 - width, 31, .56)
    if online:
        found = {h['label']: h['shape'] for h in hands}
        status = '   '.join(f'{label[0]} {found.get(label, "--")}' for label in ('Left', 'Right'))
    else:
        status = 'FOCUS: Keyboard input' if camera_status == 'unavailable' else 'D / F / J / K'
    width = cv2.getTextSize(status, FONT, .26, 1)[0][0]
    ink(frame, status, 620 - width, 48, .26, C['muted'])
    ink(frame, 'R RESET / ESC EXIT', 14, 470, .27, C['muted'])
    ink(frame, f'{fps:.0f} FPS', 580, 470, .27, C['muted'])


def draw_overlay(frame, game, now, state, camera_status):
    online = camera_status == 'live'
    if state == 'ready':
        panel(frame, (28, 97, 612, 318), C['tap'], .54)
        glow(frame, 320, 133, 170, 34, C['chord'], .20)
        ink(frame, 'HAND BEAT', 320, 137, 1.03, C['text'], 2, True)
        ink(frame, 'N E O N   P U L S E', 320, 158, .35, C['tap'], centered=True)
        for index, kind in enumerate(('tap', 'hold', 'chord')):
            x = 127 + index * 193
            data = GESTURE_HELP[kind]
            panel(frame, (x - 87, 174, x + 87, 249), C[kind], .48)
            icon(frame, x, 190, data['icon_type'], C[kind])
            ink(frame, data['display_name'], x, 216, .47, C[kind], centered=True)
            ink(frame, data['help_text'] if online else data['keyboard'], x, 239,
                .28, C['muted'], centered=True)
        panel(frame, (218, 260, 422, 290), C['tap'])
        ink(frame, 'SPACE  /  START', 320, 280, .44, centered=True)
        if online or camera_status == 'unavailable':
            hint = ('Time your strikes as notes reach the pads' if online
                    else 'D / F / J / K  -  click Keyboard input to focus')
            ink(frame, hint, 320, 307, .30, C['muted'], centered=True)
    elif state == 'countdown':
        radius = 47 + int(((-now) % 1) * 14)
        cv2.circle(frame, (320, 208), radius, C['lane'], 1, cv2.LINE_AA)
        glow(frame, 320, 208, 90, 90, C['chord'], .32)
        for offset in (0, 180):
            angle = (now * 160) % 360 + offset
            cv2.ellipse(frame, (320, 208), (radius + 8, radius + 8), 0,
                        angle, angle + 110, C['tap'], 2, cv2.LINE_AA)
        ink(frame, str(max(1, ceil(-now))), 320, 230, 2.15, C['text'], 3, True)
        ink(frame, 'GET READY', 320, 288, .43, C['tap'], centered=True)


def draw_result(game, camera_live=False, ready=False, progress=0., stamp=0.):
    """Show the final score independently of the last camera frame and gameplay HUD."""
    frame = np.full((480, 640, 3), C['background'], np.uint8)
    for side, color in ((-1, C['tap']), (1, C['chord'])):
        glow(frame, 320 + side * 185, 90, 260, 200, color, .16)
        for i in range(23):
            x = 320 + side * (68 + i * 9)
            height = round(2 + (22 - i) * (.8 + .65 * sin(i * 1.8 + stamp * 3)))
            cv2.line(frame, (x, 81 - height), (x, 81 + height), color, 3, cv2.LINE_AA)
        angle = stamp * 55 + (180 if side == 1 else 0)
        cv2.ellipse(frame, (320, 81), (47, 47), 0, angle, angle + 171, color, 2, cv2.LINE_AA)
    for radius in range(41, 15, -5):
        cv2.circle(frame, (320, 81), radius, C['lane'], 1, cv2.LINE_AA)
    cv2.circle(frame, (320, 81), 16, C['tail'], -1, cv2.LINE_AA)
    cv2.circle(frame, (320, 81), 5, C['background'], -1, cv2.LINE_AA)

    ink(frame, 'FINAL SCORE', 320, 171, .68, C['tap'], 2, True)
    score = f'{game.score:,}'
    scale = min(3.35, 535 / cv2.getTextSize(score, FONT, 1, 7)[0][0])
    baseline = 240 + round(10.5 * scale)
    glow(frame, 320, 240, 290, 86, C['tap'], .17)
    ink(frame, score, 320, baseline + 4, scale, C['tap'], 7, True)
    width = cv2.getTextSize(score, FONT, scale, 7)[0][0]
    cv2.putText(frame, score, (320 - width // 2, baseline), FONT, scale, C['text'], 7, cv2.LINE_AA)

    stats = [('MAX COMBO', game.max_combo, C['tail'])]
    stats.extend((grade, count, C[grade]) for grade, count in game.counts.items())
    for index, (label, value, color) in enumerate(stats):
        x = 113 + 138 * index
        if index:
            cv2.line(frame, (x - 69, 310), (x - 69, 352), C['lane'], 1)
        ink(frame, label, x, 320, .39, color, centered=True)
        ink(frame, value, x, 352, .8, C['text'], 2, True)
    for index, kind in enumerate(('tap', 'hold', 'chord')):
        total = sum(note['type'] == kind for note in game.notes)
        label = f'{kind.upper()}  {game.success.get(kind, 0)}/{total}'
        ink(frame, label, 160 + index * 160, 381, .39, C[kind], centered=True)

    prompt = 'Press SPACE to select a song'
    if camera_live:
        prompt = 'Hold a fist to select a song' if ready else 'Open your hand, then make a fist to select a song'
    ink(frame, prompt, 320, 422, .53, C['tap'], centered=True)
    cv2.line(frame, (200, 435), (440, 435), C['lane'], 2, cv2.LINE_AA)
    if progress:
        cv2.line(frame, (200, 435), (200 + round(240 * progress), 435), C['tap'], 3, cv2.LINE_AA)
    ink(frame, 'SPACE  Song select       R  Retry       ESC  Exit', 320, 463, .37, C['muted'], centered=True)
    return frame


def draw(frame, game, now, state, hands, fps, effects=None, held_lanes=(), timestamp=None,
         *, camera_status=None, ready_hands=(), input_lanes=(), start_cue=False,
         result_ready=False, result_progress=0.):
    stamp = time.monotonic() if timestamp is None else timestamp
    if state == 'result':
        return draw_result(game, camera_status == 'live', result_ready, result_progress, stamp)
    frame = cv2.resize(frame, (640, 480)) if frame.shape[:2] != (480, 640) else frame
    frame = portrait_background(frame)
    hands = hands if camera_status == 'live' else []
    if effects is not None:
        effects.observe(game, stamp)
    stage_trim(frame, stamp)
    if state == 'playing' and effects is not None:
        fade = max(0., 1 - (stamp - effects.combo_break_at) / .45)
        if effects.combo_tier:
            wave_age = stamp - effects.combo_wave_at
            combo_rails(frame, effects.combo_tier, 1., wave_age,
                        stamp - effects.combo_at, wave_count=effects.combo_wave_count)
            combo_track(frame, effects.combo_tier, 1., wave_age, effects.combo_wave_count)
        elif fade:
            combo_rails(frame, effects.fading_combo_tier, fade)
            combo_track(frame, effects.fading_combo_tier, fade, float('inf'), 0)
    for lane in range(4):
        x = lane * 160
        ink(frame, f'{lane + 1:02}', project_x(x + 80, NOTE_HORIZON_Y), 70,
            .28, C['muted'], centered=True)
        if camera_status != 'live':
            ink(frame, LANE_KEYS[lane], x + 80, 453, .28, C['muted'], centered=True)
    active_lane = game.active['lane'] if game.active is not None else None
    if active_lane is not None:
        x = active_lane * 160
        tracking = active_lane not in held_lanes
        color = C['tail'] if tracking else C['hold']
        for edge in (x + 2, x + 157):
            if not tracking:
                cv2.line(frame, (project_x(edge, NOTE_HORIZON_Y), NOTE_HORIZON_Y),
                         (edge, HIT_Y), color, 1)
                cv2.line(frame, (edge, HIT_Y), (edge, 479), color, 1)
                continue
            for y in range(NOTE_HORIZON_Y, 480, 12):
                end_y = min(y + 5, 479)
                cv2.line(frame, (project_x(edge, y), y), (project_x(edge, end_y), end_y), color, 1)
    strengths = effects.strengths(stamp, held_lanes, input_lanes) if effects else None
    draw_receptors(frame, active_lane, strengths, held_lanes=held_lanes,
                   timestamp=stamp, effects=effects, draw_bursts=False)
    if state == 'playing':
        note_layer = frame.copy()
        visible_until = now + NOTE_APPROACH_SECONDS + .05
        for note in game.notes:
            if note['time'] > visible_until:
                continue
            if note['state'] not in ('pending', 'holding'):
                continue
            projected_y, scale = project_note(note['time'] - now)
            y = round(projected_y)
            kind = note['type']
            if kind == 'chord':
                if NOTE_HORIZON_Y <= y <= 490:
                    first, second = [project_x(lane * 160 + 80, projected_y) for lane in note['lanes']]
                    cv2.line(note_layer, (first, y), (second, y), (85, 40, 60), max(3, round(9 * scale)), cv2.LINE_AA)
                    cv2.line(note_layer, (first, y), (second, y), C['chord'], max(1, round(4 * scale)), cv2.LINE_AA)
                    cv2.line(note_layer, (first, y), (second, y), C['text'], 1, cv2.LINE_AA)
                    for x in (first, second):
                        draw_note(note_layer, x, y, kind, scale)
                    if note['id'] in game.pending_chord_ids:
                        ink(note_layer, '1/2', (first + second) // 2, y - 8,
                            .32, C['chord'], centered=True)
                continue
            x = note['lane'] * 160 + 80
            holding = note['state'] == 'holding'
            if holding:
                y = HIT_Y
            if kind == 'hold':
                end_y = round(project_note(note['time'] + note['duration'] - now)[0])
                draw_hold_tail(note_layer, x, end_y, y, stamp)
            if not holding and NOTE_HORIZON_Y <= y <= 490:
                draw_note(note_layer, project_x(x, projected_y), y, kind, scale)
        frame[74:458] = note_layer[74:458]
    draw_receptors(frame, active_lane, timestamp=stamp, effects=effects, draw_base=False)
    if active_lane is not None:
        tracking = active_lane not in held_lanes
        ink(frame, 'TRACKING...' if tracking else 'HOLDING', project_x(active_lane * 160 + 80, 395), 395,
            .30, C['tail'] if tracking else C['hold'], centered=True)
    draw_hud(frame, game, hands, fps, camera_status, effects, stamp)
    if state == 'playing' and effects:
        combo_sparks(frame, effects.combo_tier, stamp - effects.combo_at)
    draw_overlay(frame, game, now, state, camera_status)
    if state == 'playing' and start_cue:
        glow(frame, 320, 208, 105, 45, C['tap'], .30)
        ink(frame, 'START', 320, 226, 1.65, C['text'], 3, True)
    draw_hands(frame, hands, ready_hands, active_hold=game.active)
    if state == 'playing' and effects:
        draw_judgements(frame, effects, stamp)
    return frame
