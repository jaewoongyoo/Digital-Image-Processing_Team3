from math import ceil
import time

import cv2
import numpy as np

from gesture.gesture_detector import hand_lane
from settings import FIST_ZONE_TOP, HIT_Y, RESET_Y


NOTE_COLORS = {
    'tap': ((205, 220, 222), (220, 230, 65), (245, 245, 155)),
    'hold': ((45, 205, 95), (25, 205, 85), (110, 255, 185)),
    'chord': ((245, 155, 235), (215, 100, 210), (255, 200, 245)),
}


def rounded_rect(frame, left, top, right, bottom, radius, color):
    """Filled rounded rectangle for the lane receptors."""
    cv2.rectangle(frame, (left + radius, top), (right - radius, bottom), color, -1)
    cv2.rectangle(frame, (left, top + radius), (right, bottom - radius), color, -1)
    for x in (left + radius, right - radius):
        for y in (top + radius, bottom - radius):
            cv2.circle(frame, (x, y), radius, color, -1, cv2.LINE_AA)


def draw_note(frame, x, y, kind='tap'):
    """Draw a compact, illuminated version of the silver-rimmed receptor."""
    left, right = x - 58, x + 58
    rim, surface, highlight = NOTE_COLORS[kind]
    rounded_rect(frame, left - 2, y - 8, right + 2, y + 15, 10, (12, 13, 16))
    rounded_rect(frame, left, y - 11, right, y + 11, 10, (105, 110, 114))
    rounded_rect(frame, left + 2, y - 10, right - 2, y + 8, 8, rim)
    rounded_rect(frame, left + 4, y - 9, right - 4, y + 6, 7, (38, 48, 50))
    rounded_rect(frame, left + 6, y - 8, right - 6, y + 4, 6, surface)
    rounded_rect(frame, left + 9, y - 7, right - 9, y + 1, 4, highlight)
    # Dark central inset and bright edge give the cap the reference's depth.
    cv2.rectangle(frame, (x - 18, y - 8), (x + 18, y - 3), (40, 55, 58), -1)
    cv2.line(frame, (left + 14, y - 6), (x - 22, y - 6), (255, 255, 225), 1, cv2.LINE_AA)
    cv2.line(frame, (x + 22, y - 6), (right - 14, y - 6), (255, 255, 225), 1, cv2.LINE_AA)
    cv2.line(frame, (left + 13, y + 8), (right - 13, y + 8), (210, 220, 220), 1, cv2.LINE_AA)


def draw_hold_tail(frame, x, top, bottom):
    """Bright yellow sustain ribbon matching the green hold-note head."""
    bottom = min(bottom, HIT_Y, frame.shape[0] - 1)
    if bottom <= top or bottom < 0:
        return
    left, right = max(0, x - 20), min(frame.shape[1], x + 21)
    visible_top = max(0, top)
    if left >= right or visible_top >= bottom:
        return
    region = frame[visible_top:bottom + 1, left:right]
    # Opaque gold edges and a lemon-yellow core remain visible over the camera.
    distance = np.abs(np.arange(left, right, dtype=np.float32) - x) / 20
    profile = np.clip((1 - distance) * 10, 0, 1)
    alpha = np.broadcast_to(profile[None, :, None], region.shape[:2] + (1,))
    edge = np.array((10, 155, 195), dtype=np.float32)
    core = np.array((70, 255, 255), dtype=np.float32)
    color = edge + (core - edge) * np.maximum(0, 1 - distance)[None, :, None]
    region[:] = (region * (1 - alpha) + color * alpha).astype(np.uint8)
    if 0 <= top < bottom:
        cv2.ellipse(frame, (x, top), (19, min(5, bottom - top)), 0, 0, 180,
                    (30, 245, 245), -1, cv2.LINE_AA)


class PadEffects:
    def __init__(self):
        self.strikes = [-float('inf')] * 4

    def trigger(self, lane, timestamp):
        self.strikes[lane] = timestamp

    def clear(self):
        self.strikes = [-float('inf')] * 4

    def strengths(self, timestamp, held_lanes=()):
        return [max(1.0 if lane in held_lanes else 0.0,
                    max(0.0, 1.0 - (timestamp - strike) / 0.3))
                for lane, strike in enumerate(self.strikes)]


def draw_receptors(frame, active_lane, strengths=None):
    strengths = strengths if strengths is not None else [0.0] * 4
    glow = np.zeros_like(frame)
    for lane, strength in enumerate(strengths):
        if strength <= 0:
            continue
        x = lane * 160 + 80
        color = tuple(int(c * strength) for c in (200, 150, 35))
        cv2.ellipse(glow, (x, HIT_Y), (65, 22), 0, 0, 360, color, -1, cv2.LINE_AA)
        cv2.rectangle(glow, (x - 48, HIT_Y - 65), (x + 48, HIT_Y),
                      tuple(int(c * strength) for c in (45, 30, 5)), -1)
    glow = cv2.GaussianBlur(glow, (0, 0), 9)
    cv2.add(frame, glow, dst=frame)
    for lane in range(4):
        left, right = lane * 160 + 12, (lane + 1) * 160 - 12
        # Layered dark base, silver rim, and inset cyan playing surface.
        rounded_rect(frame, left - 3, HIT_Y - 12, right + 3, HIT_Y + 28, 16, (12, 13, 16))
        rounded_rect(frame, left, HIT_Y - 17, right, HIT_Y + 20, 16, (105, 110, 114))
        rounded_rect(frame, left + 2, HIT_Y - 16, right - 2, HIT_Y + 15, 14, (185, 193, 196))
        rounded_rect(frame, left + 4, HIT_Y - 15, right - 4, HIT_Y + 10, 12, (21, 24, 27))
        rounded_rect(frame, left + 8, HIT_Y - 13, right - 8, HIT_Y + 5, 9, (185, 210, 55))
        strength = max(strengths[lane], 0.65 if active_lane == lane else 0.0)
        color = tuple(int(a + (b - a) * strength)
                      for a, b in zip((36, 39, 42), (245, 235, 130)))
        rounded_rect(frame, left + 9, HIT_Y - 12, right - 9, HIT_Y + 4, 8, color)
        if strength > 0:
            cv2.line(frame, (left + 20, HIT_Y - 8), (right - 20, HIT_Y - 8),
                     tuple(int(c * strength) for c in (255, 255, 235)), 2, cv2.LINE_AA)
        cv2.line(frame, (left + 20, HIT_Y + 14), (right - 20, HIT_Y + 14), (220, 225, 225), 1, cv2.LINE_AA)


def text(frame, label, y, scale=0.65):
    cv2.putText(frame, label, (15, y), cv2.FONT_HERSHEY_SIMPLEX, scale, (255, 255, 255), 2)


def draw(frame, game, now, state, hands, fps, effects=None, held_lanes=(), timestamp=None,
         *, camera_status=None, start_cue=False):
    frame = (frame * 0.35).astype('uint8')
    for x in (160, 320, 480):
        cv2.line(frame, (x, 90), (x, 480), (95, 95, 95), 1)
    if camera_status == 'live' and state != 'result':
        cv2.line(frame, (0, RESET_Y), (639, RESET_Y), (105, 110, 120), 1)
        text(frame, 'Raise palm above this line', RESET_Y - 9, 0.45)
        cv2.line(frame, (0, FIST_ZONE_TOP), (639, FIST_ZONE_TOP), (155, 165, 175), 1)
        cv2.putText(frame, 'HOLD zone', (527, FIST_ZONE_TOP + 16),
                    cv2.FONT_HERSHEY_SIMPLEX, 0.45, (210, 210, 210), 1, cv2.LINE_AA)
    if state == 'playing':
        hud = frame[:120].copy()
        for note in game.notes:
            if note['state'] not in ('pending', 'holding'):
                continue
            y = int(HIT_Y - 180 * (note['time'] - now))
            kind = note['type']
            if kind == 'chord':
                if -20 <= y <= 480:
                    first, second = (lane * 160 + 80 for lane in note['lanes'])
                    cv2.line(frame, (first, y), (second, y), NOTE_COLORS['chord'][0], 3, cv2.LINE_AA)
                    draw_note(frame, first, y, kind)
                    draw_note(frame, second, y, kind)
                continue
            x = note['lane'] * 160 + 80
            holding = note['state'] == 'holding'
            if holding:
                # The receptor consumes the head while the remaining tail approaches it.
                y = HIT_Y
            if kind == 'hold':
                end_y = int(HIT_Y - 180 * (note['time'] + note['duration'] - now))
                draw_hold_tail(frame, x, end_y, y)
            if not holding and -20 <= y <= 480:
                draw_note(frame, x, y, kind)
        frame[:120] = hud
        feedback = game.feedback
        if game.active is not None and feedback != 'HOLDING':
            feedback = f'{feedback}   |   HOLDING'
        text(frame, f'{now:.1f}s   {feedback}', 115)
    active_lane = game.active['lane'] if game.active is not None else None
    strengths = effects.strengths(time.monotonic() if timestamp is None else timestamp, held_lanes) if effects else None
    draw_receptors(frame, active_lane, strengths)
    for hand in hands:
        x, y = hand['center']
        lane = hand_lane((x, y))
        closed = hand['shape'] == 'FIST'
        color = (140, 245, 120) if lane is not None and closed else (215, 215, 215)
        cv2.circle(frame, (x, y), 10, color, 2, cv2.LINE_AA)
        label = f"{hand['label']} {hand['shape']}"
        if lane is not None:
            label += f' / Lane {lane + 1}'
        origin = (min(max(5, x + 14), 480), min(max(18, y - 8), 475))
        cv2.putText(frame, label, origin, cv2.FONT_HERSHEY_SIMPLEX, 0.43,
                    (15, 15, 15), 3, cv2.LINE_AA)
        cv2.putText(frame, label, origin,
                    cv2.FONT_HERSHEY_SIMPLEX, 0.43, color, 1, cv2.LINE_AA)
    text(frame, f'HAND BEAT   Score {game.score}   Combo {game.combo}', 30)
    inputs = 'Hand tracking' if camera_status == 'live' else 'D F J K'
    text(frame, f'{fps:.0f} FPS | {inputs} | ESC quit | R reset', 60, 0.5)
    if camera_status == 'unavailable':
        text(frame, 'Camera unavailable | Keyboard input active', 85, 0.5)
    if state == 'ready':
        text(frame, 'SPACE: start', 170)
        if camera_status == 'live':
            text(frame, 'HIT: Swing an open palm down through the pad.', 202, 0.5)
            text(frame, 'HOLD: Close your fist and keep that hand in the lane.', 228, 0.5)
            if 'chord' in game.success:
                text(frame, 'CHORD: Strike the two linked pads with both hands.', 254, 0.5)
        else:
            text(frame, 'D F J K: hit  |  Keep the key down for HOLD.', 202, 0.5)
            if 'chord' in game.success:
                text(frame, 'CHORD: Press both linked lane keys together.', 228, 0.5)
    elif state == 'result':
        text(frame, f'RESULT   Max combo: {game.max_combo}', 150)
        text(frame, '  '.join(f'{k}: {v}' for k, v in game.counts.items()), 190, 0.5)
        for index, (kind, success) in enumerate(game.success.items()):
            total = sum(n['type'] == kind for n in game.notes)
            text(frame, f'{kind.upper()}: {success}/{total}', 230 + 35 * index)
        text(frame, 'R: restart', 240 + 35 * len(game.success))
    if state == 'countdown' or start_cue:
        label = 'START' if start_cue else str(max(1, ceil(-now)))
        font, scale = cv2.FONT_HERSHEY_DUPLEX, 3
        (width, height), _ = cv2.getTextSize(label, font, scale, 4)
        origin = ((frame.shape[1] - width) // 2, (frame.shape[0] + height) // 2)
        cv2.putText(frame, label, origin, font, scale, (10, 18, 28), 10, cv2.LINE_AA)
        cv2.putText(frame, label, origin, font, scale, (255, 225, 100), 4, cv2.LINE_AA)
    return frame
