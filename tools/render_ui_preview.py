"""Render deterministic UI fixtures without a camera, audio, or GUI window.

Usage: python -m tools.render_ui_preview --output PATH
These are synthetic QA scenes, not recorded gameplay or a bundled chart.
"""
import argparse
from pathlib import Path
import time

import cv2
import numpy as np

from game.game_manager import GameManager
from interface.game_ui import PadEffects, draw, ink
from settings import HAND_TIMING_GRACE


def preview_landmarks(hand):
    """Synthetic display-only hand geometry, never recognition or camera data."""
    offsets = [(0, 49), (-20, 35), (-34, 22), (-43, 8), (-49, -4),
               (-24, 3), (-28, -18), (-30, -34), (-32, -48),
               (0, 0), (0, -23), (0, -43), (0, -59),
               (20, 4), (23, -18), (25, -35), (27, -48),
               (37, 13), (43, -3), (47, -16), (51, -29)]
    x, y = hand['center']
    if hand['shape'] == 'FIST':
        offsets = [(dx * .60, dy * .28 + 4) for dx, dy in offsets]
    return dict(hand, landmarks=[(int(x + dx), int(y + dy)) for dx, dy in offsets])


def scenes():
    notes = [dict(id=1, type='tap', lane=0, time=2.),
             dict(id=2, type='hold', lane=1, time=2.6, duration=1.1),
             dict(id=3, type='chord', lanes=[2, 3], time=3.9)]
    game = GameManager(notes, hand_timing_grace=HAND_TIMING_GRACE)
    hands = [dict(label='Left', center=(110, 310), shape='OPEN'),
             dict(label='Right', center=(475, 365), shape='FIST')]
    yield '01-ready', game, -3., 'ready', hands, set(), 'live'
    yield '02-countdown', game, -2., 'countdown', hands, set(), 'live'
    yield '03-notes', game, 1.8, 'playing', hands, set(), 'live'
    game.hit(0, 2.)
    yield '04-perfect', game, 2., 'playing', hands, set(), 'live'
    game.hit(1, 2.6, kind='hold', hand='Right')
    hands[1] = dict(label='Right', center=(240, 375), shape='FIST')
    yield '05-holding', game, 2.7, 'playing', hands, {1}, 'live'
    yield '06-tracking', game, 2.75, 'playing', [], set(), 'live'
    game.update(3., None)
    hands[1] = dict(label='Right', center=(560, 315), shape='OPEN')
    game.hit(2, 3.9, hand='Left')
    yield '07-chord-partial', game, 3.9, 'playing', hands, set(), 'live'
    game.hit(3, 3.95, hand='Right')
    yield '08-result', game, 4., 'result', [], set(), None
    yield '09-keyboard', GameManager(notes), -3., 'ready', [], set(), 'unavailable'


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', required=True, type=Path)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    # Neutral gradient fixture verifies contrast without inventing camera footage.
    yy, xx = np.mgrid[:480, :640]
    frame = np.stack([55 + xx // 8, 38 + yy // 9, 35 + xx // 16], axis=2).astype(np.uint8)
    effects = PadEffects()
    tiles, timings = [], []
    for index, (name, game, now, state, hands, held, camera_status) in enumerate(scenes()):
        hands = [preview_landmarks(hand) for hand in hands]
        stamp = index * .5
        if name == '04-perfect':
            effects.trigger(0, stamp)
        start = time.perf_counter()
        image = draw(frame, game, now, state, hands, 60., effects, held, stamp,
                     camera_status=camera_status, ready_hands={'Left'})
        timings.append((time.perf_counter() - start) * 1000)
        cv2.imencode('.png', image)[1].tofile(str(args.output / f'{name}.png'))
        large = cv2.resize(image, (960, 720))
        cv2.imencode('.png', large)[1].tofile(str(args.output / f'{name}-960.png'))
        tile = image.copy()
        ink(tile, name, 320, 90, .30, centered=True)
        tiles.append(tile)
    sheet = np.vstack([np.hstack(tiles[i:i + 3]) for i in range(0, 9, 3)])
    cv2.imencode('.png', sheet)[1].tofile(str(args.output / 'contact-sheet.png'))
    print(f'Rendered {len(tiles)} scenes at 640x480 and 960x720 to {args.output}')
    print(f'Render time: median {np.median(timings):.2f}ms; max {max(timings):.2f}ms (synthetic scenes)')


if __name__ == '__main__':
    main()
