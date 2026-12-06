"""Synthetic AR compositing QA; no camera capture or recorded person images."""
import argparse
from pathlib import Path

import cv2
import numpy as np

from game.game_manager import GameManager
from interface.game_ui import PadEffects, draw, ink
from settings import HAND_TIMING_GRACE
from tools.render_ui_preview import preview_landmarks
from vision.ar_scene import composite_person


def fixture():
    frame = np.full((480, 640, 3), (70, 100, 125), np.uint8)
    for x in range(0, 640, 80):
        cv2.line(frame, (x, 0), (x, 479), (90, 130, 155), 3)
    mask = np.zeros((480, 640), np.float32)
    torso = np.array([(245, 286), (395, 286), (455, 400), (460, 479), (180, 479), (185, 400)])
    cv2.fillPoly(frame, [torso], (130, 72, 48))
    cv2.fillPoly(mask, [torso], 1.)
    cv2.ellipse(frame, (320, 218), (55, 72), 0, 0, 360, (135, 178, 205), -1)
    cv2.ellipse(mask, (320, 218), (55, 72), 0, 0, 360, 1., -1)
    cv2.ellipse(frame, (320, 180), (52, 38), 0, 180, 360, (24, 20, 22), -1)
    for x in (300, 340):
        cv2.ellipse(frame, (x, 214), (6, 3), 0, 0, 360, (30, 28, 25), -1)
    cv2.ellipse(frame, (320, 248), (16, 6), 0, 0, 180, (65, 65, 110), 2)
    hands = [preview_landmarks(dict(label='Left', shape='OPEN', center=(145, 310))),
             preview_landmarks(dict(label='Right', shape='FIST', center=(505, 350)))]
    for hand in hands:
        hull = cv2.convexHull(np.asarray(hand['landmarks'], np.int32))
        cv2.fillConvexPoly(frame, hull, (135, 178, 205))
        cv2.fillConvexPoly(mask, hull, 1.)
    return frame, mask, hands


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    args.output.mkdir(parents=True, exist_ok=True)
    raw, mask, hands = fixture()
    ar, avatars = composite_person(raw, mask, hands)
    notes = [dict(id=1, type='tap', lane=0, time=2.2),
             dict(id=2, type='hold', lane=1, time=2.8, duration=1.),
             dict(id=3, type='chord', lanes=[2, 3], time=3.2)]
    game = GameManager(notes, hand_timing_grace=HAND_TIMING_GRACE)
    live = draw(ar, game, 1.8, 'playing', avatars, 60, PadEffects(), timestamp=1.,
                camera_status='live', ready_hands={'Left'})
    ready = draw(ar, game, -3., 'ready', avatars, 60, PadEffects(), timestamp=1., camera_status='live')
    images = [('01-synthetic-source', raw), ('02-person-matte', ar),
              ('03-ar-playing', live), ('04-ar-ready', ready)]
    tiles = []
    for name, frame in images:
        frame = frame.copy()
        ink(frame, 'SYNTHETIC QA FIXTURE / NOT CAMERA FOOTAGE', 320, 90, .30, centered=True)
        cv2.imencode('.png', frame)[1].tofile(str(args.output / f'{name}.png'))
        cv2.imencode('.png', cv2.resize(frame, (960, 720)))[1].tofile(str(args.output / f'{name}-960.png'))
        tiles.append(frame)
    sheet = np.vstack([np.hstack(tiles[:2]), np.hstack(tiles[2:])])
    cv2.imencode('.png', sheet)[1].tofile(str(args.output / 'ar-contact-sheet.png'))
    print(f'Wrote four synthetic AR scenes at two sizes to {args.output}')


if __name__ == '__main__':
    main()
